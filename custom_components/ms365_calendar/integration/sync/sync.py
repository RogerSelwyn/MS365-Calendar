"""Library for handling local event sync."""

import logging
import re

from homeassistant.core import HomeAssistant

from ..const_integration import EVENT_SYNC, ITEMS
from ..utils_integration import async_clean_html
from .api import MS365CalendarEventStoreService, MS365CalendarService
from .store import CalendarStore, ScopedCalendarStore

_LOGGER = logging.getLogger(__name__)


class MS365CalendarEventSyncManager:
    """Manages synchronizing events from API to local store."""

    def __init__(
        self,
        hass: HomeAssistant,
        api: MS365CalendarService,
        calendar_id: str | None = None,
        store: CalendarStore | None = None,
        exclude: list | None = None,
    ) -> None:
        """Initialize CalendarEventSyncManager."""
        self._hass = hass
        self._api = api
        self.calendar_id = calendar_id
        self._store = ScopedCalendarStore(
            ScopedCalendarStore(store, EVENT_SYNC), self.calendar_id
        )
        self._exclude = _compile_excludes(exclude)

    @property
    def store_service(self) -> MS365CalendarEventStoreService:
        """Return the local API for fetching events."""
        return MS365CalendarEventStoreService(self._store, self.calendar_id, self._api)

    @property
    def api(self) -> MS365CalendarService:
        """Return the cloud API."""
        return self._api

    async def async_list_events(self, start_date, end_date):
        """Return the set of events matching the criteria."""
        events = await self._api.async_list_events(start_date, end_date)

        filtered_events = self._filter_events(list(events))
        for event in filtered_events:
            event.clean_body = await async_clean_html(self._hass, event.body)
        return filtered_events

    def _filter_events(self, events):
        if not events or not self._exclude:
            return events

        return [
            event
            for event in events
            if not any(exclude.search(event.subject) for exclude in self._exclude)
        ]

    async def run(self, start_date, end_date) -> None:
        """Run the event sync manager."""
        # store_data = await self._store.async_load() or {}

        new_data = await self.async_list_events(
            start_date=start_date,
            end_date=end_date,
        )

        # store_data[ITEMS].update(_add_update_func(store_data, new_data))
        items = {item.object_id: item for item in new_data}
        store_data = {ITEMS: items}
        await self._store.async_save(store_data)


def _compile_excludes(excludes):
    """Compile the exclude patterns; text that is not a valid regex matches as text."""
    compiled = []
    for exclude in excludes or []:
        try:
            compiled.append(re.compile(exclude))
        except re.error:
            # _LOGGER.warning(
            #     "Exclude '%s' is not a valid regular expression (%s), "
            #     "so it is matched as plain text",
            #     exclude,
            #     err,
            # )
            compiled.append(re.compile(re.escape(exclude)))
    return compiled


# def _add_update_func(store_data, new_data) -> dict[str, Any]:
#     items = {}
#     for item in new_data:
#         items[item.object_id] = item
#     for key, value in store_data[ITEMS].items():
#         if key not in items and isinstance(value, dict):
#             items[key] = DictObj(value)
#     return items


# class DictObj:
#     """To convert from dict to object."""

#     def __init__(self, in_dict: dict):
#         assert isinstance(in_dict, dict)
#         for key, val in in_dict.items():
#             if isinstance(val, (list, tuple)):
#                 setattr(
#                     self, key, [DictObj(x) if isinstance(x, dict) else x for x in val]
#                 )
#             elif key in ["start", "end"]:
#                 setattr(self, key, parser.parse(val))
#             elif key in ["location"]:
#                 setattr(self, key, val)
#             elif key in ["sensitivity"]:
#                 setattr(self, key, EventSensitivity(val))
#             elif key in ["show_as"]:
#                 setattr(self, key, EventShowAs(val))
#             elif key in ["importance"]:
#                 setattr(self, key, ImportanceLevel(val))
#             else:
#                 setattr(self, key, DictObj(val) if isinstance(val, dict) else val)
