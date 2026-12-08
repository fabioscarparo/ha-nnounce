"""Notify platform: expose HA-nnounce as a standard Home Assistant notify entity."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.components.notify import NotifyEntity, NotifyEntityFeature
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .audio import AudioError, NoVoiceError
from .const import DOMAIN

if TYPE_CHECKING:
    from . import HannounceConfigEntry, HannounceData


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HannounceConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the HA-nnounce notify entity."""
    async_add_entities([HannounceNotifyEntity(entry.runtime_data)])


def _combine_text(message: str, title: str | None) -> str:
    """Combine an optional notification title with the message for speech."""
    cleaned_title = title.strip() if title else ""
    cleaned_message = message.strip()
    if cleaned_title and cleaned_message:
        separator = " " if cleaned_title[-1] in ".!?:" else ". "
        return f"{cleaned_title}{separator}{cleaned_message}"
    return cleaned_message or cleaned_title


class HannounceNotifyEntity(NotifyEntity):
    """Send text notifications as TTS announcements through HA-nnounce."""

    _attr_has_entity_name = True
    _attr_translation_key = "notify"
    _attr_name = None
    _attr_supported_features = NotifyEntityFeature.TITLE

    def __init__(self, runtime: HannounceData) -> None:
        """Initialize the notify entity."""
        self._runtime = runtime
        self._attr_unique_id = f"{runtime.entry.entry_id}_notify"
        self._attr_device_info = runtime.service_device_info

    async def async_send_message(
        self, message: str, title: str | None = None
    ) -> None:
        """Speak the message through HA-nnounce's TTS, chime, and quiet-hours pipeline."""
        text = _combine_text(message, title)
        targets = self._runtime.all_speakers()
        volume = self._runtime.settings.volume_level
        self._runtime.plan_playback(targets, volume)
        try:
            announcement = await self._runtime.async_create_tts(
                text, source_kind="notify"
            )
        except NoVoiceError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="no_voice"
            ) from err
        except AudioError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="audio_error",
                translation_placeholders={"error": str(err)},
            ) from err
        self._runtime.play(announcement, targets, volume)
