"""Speaker groups: "all speakers" never plays on a group next to its own members."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

from homeassistant.components.media_player import DOMAIN as MEDIA_PLAYER_DOMAIN
from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant.common import MockConfigEntry, async_capture_events

from custom_components.hannounce.const import DOMAIN, EVENT_ANNOUNCED
from custom_components.hannounce.settings import (
    CAST_GROUP_MODEL,
    describe_speakers,
    is_group_speaker,
)

from .conftest import BASE_FEATURES, needs_ffmpeg

SINGLES = ["media_player.desk", "media_player.kitchen", "media_player.living_room"]
GROUPS = ["media_player.downstairs", "media_player.whole_house"]


def _add_player(hass: HomeAssistant, entity_id: str, name: str) -> None:
    hass.states.async_set(
        entity_id,
        "idle",
        {"supported_features": BASE_FEATURES, "volume_level": 0.3, "friendly_name": name},
    )


def _register_groups(hass: HomeAssistant) -> None:
    """A Google Cast group and a Home Assistant media player group."""
    cast_entry = MockConfigEntry(domain="cast")
    cast_entry.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=cast_entry.entry_id,
        identifiers={("cast", "whole-house-group")},
        name="Whole house",
        model=CAST_GROUP_MODEL,
    )
    entities = er.async_get(hass)
    entities.async_get_or_create(
        MEDIA_PLAYER_DOMAIN,
        "cast",
        "unique_whole_house",
        suggested_object_id="whole_house",
        device_id=device.id,
        supported_features=BASE_FEATURES,
    )
    _add_player(hass, "media_player.whole_house", "Whole house")
    entities.async_get_or_create(
        MEDIA_PLAYER_DOMAIN,
        "group",
        "unique_downstairs",
        suggested_object_id="downstairs",
        supported_features=BASE_FEATURES,
    )
    _add_player(hass, "media_player.downstairs", "Downstairs")


async def test_all_speakers_leaves_out_groups(
    hass: HomeAssistant, players, setup_integration
) -> None:
    _register_groups(hass)
    entry = await setup_integration()
    runtime = entry.runtime_data

    # Groups are still offered to the user, and flagged as groups
    assert runtime.speakers() == sorted(SINGLES + GROUPS)
    described = {s["entity_id"]: s["group"] for s in describe_speakers(hass, runtime.speakers())}
    assert described == {**dict.fromkeys(SINGLES, False), **dict.fromkeys(GROUPS, True)}
    assert all(is_group_speaker(hass, entity_id) for entity_id in GROUPS)

    # "All speakers" is the single speakers only
    assert runtime.all_speakers() == SINGLES
    assert runtime.intercom_targets("no-route", None) == SINGLES


async def test_all_speakers_falls_back_to_groups(
    hass: HomeAssistant, players, setup_integration
) -> None:
    _register_groups(hass)
    entry = await setup_integration(speakers=GROUPS)

    # With nothing but groups, the groups are "all speakers"
    assert entry.runtime_data.all_speakers() == GROUPS


@needs_ffmpeg
async def test_announce_targets_skip_groups_unless_chosen(
    hass: HomeAssistant, players, setup_integration, make_wav, tmp_path
) -> None:
    _register_groups(hass)
    hass.config.allowlist_external_dirs = {str(tmp_path)}
    await setup_integration()
    wav = str(make_wav())

    async def announce(target: dict | None = None) -> list[str]:
        response = await hass.services.async_call(
            DOMAIN, "announce", {"file": wav, "chime": "none"}, target=target,
            blocking=True, return_response=True,
        )
        await hass.async_block_till_done(wait_background_tasks=True)
        return response["targets"]

    # No target, or every entity: the single speakers
    assert await announce() == SINGLES
    assert await announce({"entity_id": "all"}) == SINGLES

    # An area with a group and one of its members: the member
    living = ar.async_get(hass).async_create("Living")
    entities = er.async_get(hass)
    entities.async_update_entity("media_player.kitchen", area_id=living.id)
    entities.async_update_entity("media_player.downstairs", area_id=living.id)
    assert await announce({"area_id": living.id}) == ["media_player.kitchen"]

    # A group chosen by name still plays
    assert await announce({"entity_id": "media_player.whole_house"}) == ["media_player.whole_house"]


@needs_ffmpeg
async def test_notify_skips_groups(
    hass: HomeAssistant, players, setup_integration, make_wav
) -> None:
    _register_groups(hass)
    await setup_integration()
    hass.config.components.add("tts")
    wav_bytes = make_wav("notify.wav", seconds=0.8).read_bytes()
    events = async_capture_events(hass, EVENT_ANNOUNCED)

    with (
        patch("homeassistant.components.tts.async_resolve_engine", return_value="tts.piper"),
        patch(
            "homeassistant.components.tts.generate_media_source_id",
            return_value="media-source://tts/piper?message=Door",
        ),
        patch(
            "homeassistant.components.tts.async_get_media_source_audio",
            new=AsyncMock(return_value=("wav", wav_bytes)),
        ),
    ):
        await hass.services.async_call(
            "notify", "send_message",
            {"entity_id": "notify.ha_nnounce", "message": "Front door"},
            blocking=True,
        )
        await hass.async_block_till_done(wait_background_tasks=True)

    assert len(events) == 1
    assert events[0].data["targets"] == SINGLES
    for group in GROUPS:
        assert players.calls_for(group, "play_media") == []
