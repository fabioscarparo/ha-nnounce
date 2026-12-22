"""What happens to a message after it is recorded: who gets it, who failed, when it is deleted."""

from __future__ import annotations

import os
import tempfile
import time
from datetime import timedelta
from unittest.mock import patch

import pytest
from homeassistant.components.media_player import DOMAIN as MEDIA_PLAYER_DOMAIN
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import async_fire_time_changed

from custom_components.hannounce.const import DOMAIN
from custom_components.hannounce.routes import Route, RouteOwner, Routes

from .conftest import BASE_FEATURES, needs_ffmpeg, ws_call

KITCHEN = "media_player.kitchen"
DESK = "media_player.desk"
SONOS = "media_player.living_room"
ECHO = "media_player.echo"


async def _announce(hass: HomeAssistant, **data) -> dict:
    return await hass.services.async_call(
        DOMAIN, "announce", {"chime": "soft", "wait": True, **data}, blocking=True, return_response=True
    )


# How long recordings are kept


@needs_ffmpeg
async def test_messages_are_deleted_without_a_new_one(hass: HomeAssistant, players, setup_integration) -> None:
    announcer = (await setup_integration()).runtime_data.announcer
    await _announce(hass, entity_id=KITCHEN)
    (path,) = announcer.folder.iterdir()

    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=6))
    await hass.async_block_till_done(wait_background_tasks=True)
    assert path.exists() and announcer.last is not None

    announcer.last.created -= 3601
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=12))
    await hass.async_block_till_done(wait_background_tasks=True)
    assert not path.exists()
    assert announcer.last is None


async def test_leftovers_of_a_crash_are_deleted(hass: HomeAssistant, players, setup_integration, tmp_path) -> None:
    """Nobody else knows the files of a run that ended without cleaning up."""
    with patch.object(tempfile, "tempdir", str(tmp_path)):
        crashed = tmp_path / "hannounce_crashed"
        other = tmp_path / "something_else"
        old, recent, foreign = crashed / "old.mp3", crashed / "recent.mp3", other / "old.mp3"
        for path in (old, recent, foreign):
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(b"voice")
        hour_ago = time.time() - 3700
        os.utime(old, (hour_ago, hour_ago))
        os.utime(foreign, (hour_ago, hour_ago))
        (tmp_path / "hannounce_link").symlink_to(other)

        await setup_integration()
        assert not old.exists() and recent.exists() and foreign.exists()

        os.utime(recent, (hour_ago, hour_ago))
        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=6))
        await hass.async_block_till_done(wait_background_tasks=True)
        assert not recent.exists() and foreign.exists()


@needs_ffmpeg
async def test_files_are_deleted_when_home_assistant_stops(hass: HomeAssistant, players, setup_integration) -> None:
    announcer = (await setup_integration()).runtime_data.announcer
    await _announce(hass, entity_id=KITCHEN)
    folder = announcer.folder
    assert list(folder.iterdir())
    await hass.async_stop(force=True)
    assert not folder.exists()


@needs_ffmpeg
async def test_silent_recording_leaves_no_file(
    hass: HomeAssistant, players, setup_integration, make_wav, tmp_path
) -> None:
    hass.config.allowlist_external_dirs = {str(tmp_path)}
    announcer = (await setup_integration()).runtime_data.announcer
    with pytest.raises(HomeAssistantError) as err:
        await _announce(hass, entity_id=KITCHEN, file=str(make_wav(silent=True)))
    assert err.value.translation_key == "no_voice"
    assert list(announcer.folder.iterdir()) == []


# Speakers that fail or can't be reached


@pytest.fixture
def refusing(hass: HomeAssistant, players) -> set[str]:
    """Make some speakers refuse the message."""
    speakers: set[str] = set()
    play_media = hass.services.async_services_internal()[MEDIA_PLAYER_DOMAIN]["play_media"].job.target

    async def play(call: ServiceCall) -> None:
        if call.data["entity_id"] in speakers or set(call.data["entity_id"]) & speakers:
            raise HomeAssistantError("speaker refused the file")
        await play_media(call)

    hass.services.async_register(MEDIA_PLAYER_DOMAIN, "play_media", play)
    return speakers


@needs_ffmpeg
async def test_wait_reports_speakers_that_failed(
    hass: HomeAssistant, players, setup_integration, refusing: set[str]
) -> None:
    await setup_integration()
    response = await _announce(hass, entity_id=[KITCHEN, DESK])
    assert (response["targets"], response["failed"]) == ([KITCHEN, DESK], [])

    refusing.add(KITCHEN)
    response = await _announce(hass, entity_id=[KITCHEN, DESK])
    assert (response["targets"], response["failed"]) == ([DESK], [KITCHEN])
    assert hass.states.get(KITCHEN).attributes["volume_level"] == 0.3

    refusing.add(DESK)
    with pytest.raises(HomeAssistantError) as err:
        await _announce(hass, entity_id=[KITCHEN, DESK])
    assert err.value.translation_key == "play_failed"
    assert "media_player.kitchen: speaker refused the file" in err.value.translation_placeholders["error"]

    # Without waiting nobody knows yet, so nothing is claimed
    response = await _announce(hass, entity_id=[KITCHEN], wait=False)
    assert response["targets"] == [KITCHEN] and "failed" not in response
    await hass.async_block_till_done(wait_background_tasks=True)


@needs_ffmpeg
async def test_echo_without_alexa_support_does_not_block_the_others(
    hass: HomeAssistant, players, setup_integration, hass_ws_client, caplog
) -> None:
    er.async_get(hass).async_get_or_create(
        "media_player", "alexa_media", "echo", suggested_object_id="echo", supported_features=BASE_FEATURES
    )
    hass.states.async_set(ECHO, "idle", {"supported_features": BASE_FEATURES, "volume_level": 0.3})
    entry = await setup_integration(speakers=[KITCHEN, ECHO])
    response = await _announce(hass)
    assert response["targets"] == [KITCHEN]
    assert len(players.calls_for(KITCHEN, "play_media")) == 1
    assert caplog.text.count(f"Message not sent to {ECHO}") == 1

    # Same when support is on but Home Assistant has no external address
    hass.config_entries.async_update_entry(entry, options={**entry.options, "alexa_support": True})
    await hass.config_entries.async_reload(entry.entry_id)
    assert (await _announce(hass))["targets"] == [KITCHEN]
    with pytest.raises(HomeAssistantError) as err:
        await _announce(hass, entity_id=ECHO)
    assert err.value.translation_key == "external_https_required"


# Waiting for the end of the message


@needs_ffmpeg
@pytest.mark.parametrize("busy", [False, True])
async def test_speaker_that_never_shows_the_message(
    hass: HomeAssistant, players, setup_integration, busy: bool
) -> None:
    """A Sonos plays messages over the music, and its state never changes."""
    await setup_integration()
    if busy:  # with a source that has no content to compare
        state = hass.states.get(SONOS)
        hass.states.async_set(SONOS, "playing", dict(state.attributes))

    async def clip(call: ServiceCall) -> None:
        players.calls.append(("play_media", dict(call.data)))

    hass.services.async_register(MEDIA_PLAYER_DOMAIN, "play_media", clip)
    started = time.monotonic()
    response = await _announce(hass, entity_id=SONOS)
    took = time.monotonic() - started
    assert response["targets"] == [SONOS]
    assert response["duration"] <= took < response["duration"] + 3


# Volume of a replay


@needs_ffmpeg
async def test_replay_at_the_volume_of_the_speaker(hass: HomeAssistant, players, setup_integration) -> None:
    await setup_integration()
    await _announce(hass, entity_id=KITCHEN)
    assert [c["volume_level"] for c in players.calls_for(KITCHEN, "volume_set")] == [0.7, 0.3]
    players.calls.clear()
    await hass.services.async_call(DOMAIN, "replay", {"volume": "keep", "wait": True}, blocking=True)
    assert [name for name, _data in players.calls] == ["play_media"]


# Long messages


@needs_ffmpeg
async def test_only_recordings_have_a_longest_message(
    hass: HomeAssistant, players, setup_integration, make_wav
) -> None:
    runtime = (await setup_integration(max_duration=2, chime="none")).runtime_data
    speech = make_wav(seconds=6).read_bytes()

    async def generate(*_args) -> tuple[str, bytes]:
        return "wav", speech

    with (
        patch("homeassistant.components.tts.generate_media_source_id", return_value="media-source://tts/x"),
        patch("homeassistant.components.tts.async_get_media_source_audio", generate),
        patch.object(type(runtime), "tts_engine", return_value="tts.test"),
    ):
        text = await runtime.async_create_tts("A long text", source_kind="service")
    assert text.duration > 6

    pcm = make_wav("intercom.wav", seconds=6, rate=48000).read_bytes()[44:]
    await runtime.async_play_pcm(pcm, KITCHEN, None)
    assert runtime.announcer.last.duration < 3
    await hass.async_block_till_done(wait_background_tasks=True)


# Routes of the intercom


def test_routes_belong_to_who_chose_them() -> None:
    routes = Routes()
    anna, ben = RouteOwner("anna", "phone"), RouteOwner("ben", "phone")
    tablet = RouteOwner("anna", "tablet")
    for owner, speaker in ((anna, KITCHEN), (tablet, SONOS), (ben, DESK)):
        routes.put(owner, Route([speaker], None, None))

    assert routes.take(anna).targets == [KITCHEN]
    assert routes.take(ben).targets == [DESK]
    assert routes.take(ben) is None  # used once
    # The app may open the intercom with another login of the same user
    assert routes.take(RouteOwner("anna", "app")).targets == [SONOS]

    with patch("custom_components.hannounce.routes.ROUTE_TTL", -1):
        routes.put(anna, Route([KITCHEN], None, None))
    assert routes.take(anna) is None


@needs_ffmpeg
async def test_replay_command_at_the_volume_of_the_speaker(
    hass: HomeAssistant, players, setup_integration, hass_ws_client
) -> None:
    await setup_integration()
    await _announce(hass, entity_id=KITCHEN)
    players.calls.clear()
    client = await hass_ws_client(hass)
    assert (await ws_call(client, {"type": f"{DOMAIN}/replay", "volume": "keep"}))["success"]
    await hass.async_block_till_done(wait_background_tasks=True)
    assert [name for name, _data in players.calls] == ["play_media"]
