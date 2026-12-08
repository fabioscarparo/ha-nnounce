"""Binary sensor platform: live Quiet Hours active status for HA-nnounce."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.core import Event, EventStateChangedData, HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import (
    async_track_state_change_event,
    async_track_time_change,
)

from .settings import parse_clock

if TYPE_CHECKING:
    from . import HannounceConfigEntry, HannounceData


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HannounceConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the HA-nnounce quiet hours active binary sensor."""
    async_add_entities([HannounceQuietHoursBinarySensor(entry.runtime_data)])


class HannounceQuietHoursBinarySensor(BinarySensorEntity):
    """Report whether HA-nnounce quiet hours are currently active."""

    _attr_has_entity_name = True
    _attr_translation_key = "quiet_hours_active"
    _attr_should_poll = False

    def __init__(self, runtime: HannounceData) -> None:
        """Initialize the quiet hours binary sensor."""
        self._runtime = runtime
        self._attr_unique_id = f"{runtime.entry.entry_id}_quiet_hours_active"
        self._attr_device_info = runtime.service_device_info

    @property
    def is_on(self) -> bool:
        """Return True when quiet hours are active via switch, entity, or schedule."""
        return self._runtime.is_quiet_active()

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose quiet hours mode, cap volume, target speakers, and active reason."""
        settings = self._runtime.settings
        return {
            "mode": settings.quiet_mode,
            "volume": settings.quiet_volume,
            "speakers": list(settings.quiet_speakers),
            "reason": self._runtime.quiet_reason(),
        }

    @callback
    def _handle_update(self) -> None:
        self.async_write_ha_state()

    @callback
    def _handle_event(self, _event: Event[EventStateChangedData]) -> None:
        self.async_write_ha_state()

    @callback
    def _handle_time(self, _now: datetime) -> None:
        self.async_write_ha_state()

    async def async_added_to_hass(self) -> None:
        """Subscribe to the manual switch, optional trigger entity, and schedule bounds."""
        await super().async_added_to_hass()
        self.async_on_remove(
            self._runtime.async_add_quiet_listener(self._handle_update)
        )
        settings = self._runtime.settings
        if not settings.quiet_hours:
            return
        if settings.quiet_entity:
            self.async_on_remove(
                async_track_state_change_event(
                    self.hass, [settings.quiet_entity], self._handle_event
                )
            )
        start = parse_clock(settings.quiet_start)
        end = parse_clock(settings.quiet_end)
        if start is not None and end is not None and start != end:
            for boundary in (start, end):
                self.async_on_remove(
                    async_track_time_change(
                        self.hass,
                        self._handle_time,
                        hour=boundary.hour,
                        minute=boundary.minute,
                        second=boundary.second,
                    )
                )
