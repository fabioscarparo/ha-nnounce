"""Tests for native HA-nnounce entities: notify, switch, and binary_sensor."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.const import STATE_OFF, STATE_ON
from homeassistant.core import HomeAssistant, State
from homeassistant.exceptions import HomeAssistantError
from pytest_homeassistant.common import async_capture_events, mock_restore_cache

from custom_components.hannounce.const import DOMAIN, EVENT_ANNOUNCED

from .conftest import needs_ffmpeg, ws_call


async def test_core_entities_created_and_unloaded(
    hass: HomeAssistant, players, setup_integration
) -> None:
    entry = await setup_integration(intercom=False)

    assert hass.states.get("notify.ha_nnounce") is not None
    assert hass.states.get("switch.ha_nnounce_quiet_hours").state == STATE_OFF
    sensor = hass.states.get("binary_sensor.ha_nnounce_quiet_hours_active")
    assert sensor is not None
    assert sensor.state == STATE_OFF
    assert sensor.attributes["reason"] is None
    assert sensor.attributes["mode"] == "cap_volume"

    assert await hass.config_entries.async_unload(entry.entry_id)
    assert hass.states.get("notify.ha_nnounce").state == "unavailable"
    assert hass.states.get("switch.ha_nnounce_quiet_hours").state == "unavailable"
    assert hass.states.get("binary_sensor.ha_nnounce_quiet_hours_active").state == "unavailable"


@needs_ffmpeg
async def test_notify_entity_speaks_message_and_title(
    hass: HomeAssistant, players, setup_integration, make_wav
) -> None:
    await setup_integration()
    wav_bytes = make_wav("notify.wav", seconds=0.8).read_bytes()
    hass.config.components.add("tts")
    events = async_capture_events(hass, EVENT_ANNOUNCED)

    with (
        patch("homeassistant.components.tts.async_resolve_engine", return_value="tts.piper"),
        patch(
            "homeassistant.components.tts.generate_media_source_id",
            return_value="media-source://tts/piper?message=Door",
        ) as mock_gen,
        patch(
            "homeassistant.components.tts.async_get_media_source_audio",
            new=AsyncMock(return_value=("wav", wav_bytes)),
        ),
    ):
        await hass.services.async_call(
            "notify",
            "send_message",
            {
                "entity_id": "notify.ha_nnounce",
                "title": "Front door",
                "message": "Person detected",
            },
            blocking=True,
        )
        await hass.async_block_till_done(wait_background_tasks=True)

        mock_gen.assert_called_with(
            hass, "Front door. Person detected", engine="tts.piper", language=None
        )
        assert len(events) == 1
        assert events[0].data["source"] == "notify"
        assert set(events[0].data["targets"]) == {
            "media_player.desk",
            "media_player.kitchen",
            "media_player.living_room",
        }
        # NotifyEntity records ISO timestamp state on send
        notify_state = hass.states.get("notify.ha_nnounce")
        assert notify_state.state not in ("unknown", "unavailable")

        # Title with trailing punctuation does not get an extra period
        await hass.services.async_call(
            "notify",
            "send_message",
            {
                "entity_id": "notify.ha_nnounce",
                "title": "Alert!",
                "message": "Water leak",
            },
            blocking=True,
        )
        await hass.async_block_till_done(wait_background_tasks=True)
        mock_gen.assert_called_with(
            hass, "Alert! Water leak", engine="tts.piper", language=None
        )


@needs_ffmpeg
async def test_quiet_hours_switch_and_binary_sensor(
    hass: HomeAssistant, players, setup_integration, hass_ws_client, make_wav, tmp_path
) -> None:
    hass.config.allowlist_external_dirs = {str(tmp_path)}
    hass.states.async_set("input_boolean.sleep_mode", STATE_OFF)
    await setup_integration(
        quiet_hours=True,
        quiet_start="00:00:00",
        quiet_end="00:00:00",
        quiet_mode="cap_volume",
        quiet_volume=25,
        quiet_entity="input_boolean.sleep_mode",
    )

    assert hass.states.get("switch.ha_nnounce_quiet_hours").state == STATE_OFF
    assert hass.states.get("binary_sensor.ha_nnounce_quiet_hours_active").state == STATE_OFF

    # Turning on the manual quiet switch activates quiet hours immediately
    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": "switch.ha_nnounce_quiet_hours"}, blocking=True
    )
    assert hass.states.get("switch.ha_nnounce_quiet_hours").state == STATE_ON
    sensor = hass.states.get("binary_sensor.ha_nnounce_quiet_hours_active")
    assert sensor.state == STATE_ON
    assert sensor.attributes["reason"] == "manual"

    # WebSocket info reflects active manual quiet mode and entity IDs
    client = await hass_ws_client(hass)
    info = (await ws_call(client, {"type": f"{DOMAIN}/info"}))["result"]
    assert info["quiet"]["active"] is True
    assert info["quiet"]["manual"] is True
    assert info["quiet"]["reason"] == "manual"
    assert info["quiet"]["switch_entity_id"] == "switch.ha_nnounce_quiet_hours"
    assert info["quiet"]["sensor_entity_id"] == "binary_sensor.ha_nnounce_quiet_hours_active"

    # Announcements are capped at 25% while manual switch is on
    players.set_volume("media_player.kitchen", 0.5)
    await hass.services.async_call(
        DOMAIN,
        "announce",
        {
            "entity_id": "media_player.kitchen",
            "file": str(make_wav()),
            "volume": 80,
            "chime": "none",
            "wait": True,
        },
        blocking=True,
    )
    assert [c["volume_level"] for c in players.calls_for("media_player.kitchen", "volume_set")] == [0.25, 0.5]

    # Turning off manual switch deactivates quiet hours
    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": "switch.ha_nnounce_quiet_hours"}, blocking=True
    )
    assert hass.states.get("switch.ha_nnounce_quiet_hours").state == STATE_OFF
    sensor = hass.states.get("binary_sensor.ha_nnounce_quiet_hours_active")
    assert sensor.state == STATE_OFF
    assert sensor.attributes["reason"] is None

    # External quiet_entity activates the binary sensor reactively with reason="entity"
    hass.states.async_set("input_boolean.sleep_mode", STATE_ON)
    await hass.async_block_till_done()
    sensor = hass.states.get("binary_sensor.ha_nnounce_quiet_hours_active")
    assert sensor.state == STATE_ON
    assert sensor.attributes["reason"] == "entity"

    hass.states.async_set("input_boolean.sleep_mode", STATE_OFF)
    await hass.async_block_till_done()
    assert hass.states.get("binary_sensor.ha_nnounce_quiet_hours_active").state == STATE_OFF


async def test_quiet_hours_switch_restores_state_and_blocks_notify_in_skip_mode(
    hass: HomeAssistant, players, setup_integration
) -> None:
    mock_restore_cache(hass, [State("switch.ha_nnounce_quiet_hours", STATE_ON)])
    # Even when schedule quiet_hours=False, restored manual switch enforces quiet_mode="skip"
    await setup_integration(quiet_hours=False, quiet_mode="skip")

    assert hass.states.get("switch.ha_nnounce_quiet_hours").state == STATE_ON
    sensor = hass.states.get("binary_sensor.ha_nnounce_quiet_hours_active")
    assert sensor.state == STATE_ON
    assert sensor.attributes["reason"] == "manual"

    with pytest.raises(HomeAssistantError) as err:
        await hass.services.async_call(
            "notify",
            "send_message",
            {"entity_id": "notify.ha_nnounce", "message": "Do not wake"},
            blocking=True,
        )
    assert err.value.translation_key == "quiet_hours"
