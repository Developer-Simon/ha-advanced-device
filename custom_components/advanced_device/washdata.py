"""Optional coupling to a ha_washdata config entry.

Reads only public interfaces of WashData: the cycle events (filtered by the
entry id in their data) and the entities of the WashData device, found through
the entity registry by ``config_entry_id`` and ``translation_key``.
"""

from __future__ import annotations

import logging
from collections.abc import Callable

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import Event, EventStateChangedData, HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_track_state_change_event

_LOGGER = logging.getLogger(__name__)

WASHDATA_DOMAIN = "ha_washdata"
EVENT_CYCLE_STARTED = "ha_washdata_cycle_started"
EVENT_CYCLE_ENDED = "ha_washdata_cycle_ended"

KEY_STATE = "washer_state"
# Own sensor key -> WashData translation_key whose state it mirrors.
MIRROR_SENSORS: dict[str, str] = {
    "washdata_program": "washer_program",
    "washdata_time_remaining": "time_remaining",
    "washdata_progress": "cycle_progress",
}
_TRANSLATION_KEYS = (KEY_STATE, *MIRROR_SENSORS.values())


class WashDataLink:
    """Forwards WashData state and cycle changes to the runtime."""

    def __init__(
        self,
        hass: HomeAssistant,
        washdata_entry_id: str,
        on_state: Callable[[str | None], None],
        on_cycle: Callable[[bool], None],
    ) -> None:
        self.hass = hass
        self.washdata_entry_id = washdata_entry_id
        self._on_state = on_state
        self._on_cycle = on_cycle
        self.entity_ids: dict[str, str] = {}
        self._unsubs: list[Callable[[], None]] = []

    async def async_start(self) -> bool:
        """Subscribe to the cycle events and the state entity. False unless the entry is loaded."""
        entry = self.hass.config_entries.async_get_entry(self.washdata_entry_id)
        if entry is None or entry.state is not ConfigEntryState.LOADED:
            return False

        ent_reg = er.async_get(self.hass)
        for reg_entry in er.async_entries_for_config_entry(ent_reg, self.washdata_entry_id):
            if reg_entry.translation_key in _TRANSLATION_KEYS:
                self.entity_ids[reg_entry.translation_key] = reg_entry.entity_id

        for event_type in (EVENT_CYCLE_STARTED, EVENT_CYCLE_ENDED):
            self._unsubs.append(
                self.hass.bus.async_listen(event_type, self._make_cycle_handler(event_type))
            )

        state_entity = self.entity_ids.get(KEY_STATE)
        if state_entity is not None:
            self._unsubs.append(
                async_track_state_change_event(self.hass, [state_entity], self._on_state_event)
            )
            current = self.hass.states.get(state_entity)
            self._on_state(_state_value(current.state) if current else None)
        else:
            _LOGGER.debug("WashData entry %s has no state entity yet", self.washdata_entry_id)
        return True

    @callback
    def async_stop(self) -> None:
        """Remove all listeners."""
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()

    def _make_cycle_handler(self, event_type: str) -> Callable[[Event], None]:
        started = event_type == EVENT_CYCLE_STARTED

        @callback
        def _handle(event: Event) -> None:
            if event.data.get("entry_id") == self.washdata_entry_id:
                self._on_cycle(started)

        return _handle

    @callback
    def _on_state_event(self, event: Event[EventStateChangedData]) -> None:
        new_state = event.data["new_state"]
        self._on_state(_state_value(new_state.state) if new_state else None)


def _state_value(raw: str) -> str | None:
    return None if raw in (STATE_UNAVAILABLE, STATE_UNKNOWN) else raw
