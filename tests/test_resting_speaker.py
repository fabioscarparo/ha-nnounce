"""Speakers that are off at rest, like Google Cast: Home Assistant hides their volume then."""

from __future__ import annotations

from collections.abc import AsyncGenerator

import pytest
from homeassistant.components.media_player import (
    DATA_COMPONENT,
    MediaPlayerEntity,
    MediaPlayerEntityFeature,
    MediaPlayerState,
)
from homeassistant.components.media_player import DOMAIN as MEDIA_PLAYER_DOMAIN
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component

from custom_components.hannounce.const import DOMAIN

from .conftest import needs_ffmpeg

pytestmark = needs_ffmpeg

SPEAKER = "media_player.hallway"


class RestingSpeaker(MediaPlayerEntity):
    """A real media player that is off until it plays, and idle afterwards."""

    _attr_should_poll = False
    _attr_supported_features = (
        MediaPlayerEntityFeature.PLAY_MEDIA
        | MediaPlayerEntityFeature.VOLUME_SET
        | MediaPlayerEntityFeature.VOLUME_MUTE
    )

    def __init__(self, volume: float | None = 0.3, muted: bool = False) -> None:
        self.entity_id = SPEAKER
        self._attr_state = MediaPlayerState.OFF
        self._attr_volume_level = volume
        self._attr_is_volume_muted = muted
        self.played_at: list[tuple[float | None, bool | None]] = []
        self.timer = None

    async def async_set_volume_level(self, volume: float) -> None:
        self._attr_volume_level = volume
        self.async_write_ha_state()

    async def async_mute_volume(self, mute: bool) -> None:
        self._attr_is_volume_muted = mute
        self.async_write_ha_state()

    async def async_play_media(self, media_type, media_id, **kwargs) -> None:
        self.played_at.append((self.volume_level, self.is_volume_muted))
        self._attr_state = MediaPlayerState.PLAYING
        self._attr_media_content_id = media_id
        self.async_write_ha_state()
        self.timer = self.hass.loop.call_later(0.1, self._stop)

    def _stop(self) -> None:
        self._attr_state = MediaPlayerState.IDLE
        self.async_write_ha_state()


@pytest.fixture
async def add_speaker(hass: HomeAssistant) -> AsyncGenerator:
    """Add a speaker at rest."""
    assert await async_setup_component(hass, MEDIA_PLAYER_DOMAIN, {})
    added: list[RestingSpeaker] = []

    async def add(speaker: RestingSpeaker) -> RestingSpeaker:
        await hass.data[DATA_COMPONENT].async_add_entities([speaker])
        state = hass.states.get(SPEAKER)
        assert state.state == "off"
        assert "volume_level" not in state.attributes
        assert "is_volume_muted" not in state.attributes
        added.append(speaker)
        return speaker

    yield add
    for speaker in added:
        if speaker.timer:
            speaker.timer.cancel()


async def _announce(hass: HomeAssistant, **data) -> None:
    await hass.services.async_call(
        DOMAIN, "announce", {"entity_id": SPEAKER, "chime": "soft", "wait": True, **data}, blocking=True
    )


async def test_volume_and_mute_are_restored(hass: HomeAssistant, add_speaker, setup_integration) -> None:
    speaker = await add_speaker(RestingSpeaker(volume=0.3, muted=True))
    await setup_integration()
    await _announce(hass)
    assert speaker.played_at == [(0.7, False)]
    assert (speaker.volume_level, speaker.is_volume_muted) == (0.3, True)


@pytest.mark.parametrize(("volume", "expected"), [(0.9, 0.25), (0.1, 0.1)])
async def test_quiet_hours_cap_the_speaker_volume(
    hass: HomeAssistant, add_speaker, setup_integration, volume: float, expected: float
) -> None:
    """Messages at the speaker's own volume are capped too, and only when louder than the cap."""
    speaker = await add_speaker(RestingSpeaker(volume=volume))
    await setup_integration(set_volume=False, quiet_mode="cap_volume", quiet_volume=25)
    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": "switch.ha_nnounce_quiet_hours"}, blocking=True
    )
    await _announce(hass)
    assert speaker.played_at == [(expected, False)]
    assert speaker.volume_level == volume


async def test_player_that_cannot_tell_its_volume(hass: HomeAssistant, add_speaker, setup_integration) -> None:
    """A player that fails when asked for the volume still gets the message."""

    class Broken(RestingSpeaker):
        @property
        def volume_level(self) -> float | None:
            if self.state == MediaPlayerState.OFF:
                raise KeyError("volume")
            return self._attr_volume_level

        async def async_play_media(self, media_type, media_id, **kwargs) -> None:
            self._attr_state = MediaPlayerState.PLAYING
            await super().async_play_media(media_type, media_id, **kwargs)

    speaker = await add_speaker(Broken())
    await setup_integration()
    await _announce(hass)
    assert speaker.played_at == [(0.7, False)]
