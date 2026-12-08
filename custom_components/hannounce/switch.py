"""Switch platform: manual Quiet Hours (Do Not Disturb) toggle for HA-nnounce."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import STATE_ON
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

if TYPE_CHECKING:
    from . import HannounceConfigEntry, HannounceData


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HannounceConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the HA-nnounce quiet hours switch."""
    async_add_entities([HannounceQuietHoursSwitch(entry.runtime_data)])


class HannounceQuietHoursSwitch(SwitchEntity, RestoreEntity):
    """Manually enable Quiet Hours (DND) on demand without editing options."""

    _attr_has_entity_name = True
    _attr_translation_key = "quiet_hours"
    _attr_should_poll = False

    def __init__(self, runtime: HannounceData) -> None:
        """Initialize the quiet hours switch."""
        self._runtime = runtime
        self._attr_unique_id = f"{runtime.entry.entry_id}_quiet_hours"
        self._attr_device_info = runtime.service_device_info

    @property
    def is_on(self) -> bool:
        """Return True when manual quiet hours are active."""
        return self._runtime.quiet_manual

    async def async_added_to_hass(self) -> None:
        """Restore the previous manual quiet mode state across restarts."""
        await super().async_added_to_hass()
        last_state = await self.async_get_last_state()
        if last_state is not None and last_state.state == STATE_ON:
            self._runtime.set_quiet_manual(True)
        self.async_on_remove(
            self._runtime.async_add_quiet_listener(self.async_write_ha_state)
        )

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Enable manual quiet hours."""
        self._runtime.set_quiet_manual(True)
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Disable manual quiet hours."""
        self._runtime.set_quiet_manual(False)
        self.async_write_ha_state()
