# pylint: disable=unused-argument,line-too-long,wrong-import-order
"""Test main calendar testing."""

from copy import deepcopy
from datetime import date, datetime, timedelta
import logging
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest
from requests.exceptions import HTTPError, ReadTimeout
from requests_mock import Mocker

from homeassistant.components.calendar import DOMAIN as CALENDAR_DOMAIN, SERVICE_GET_EVENTS
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from ..helpers.mock_config_entry import MS365MockConfigEntry
from ..helpers.utils import check_entity_state, mock_call, utcnow
from .const_integration import DOMAIN, FULL_INIT_ENTITY_NO, URL
from .data_integration.state import (
    BASE_STATE_CAL1,
    BASE_STATE_CAL2,
    LOCATION_STATE,
    MEETING_STATE,
)
from .helpers_integration.mocks import MS365MOCKS
from .helpers_integration.utils_integration import (
    location_fields,
    meeting_fields,
    update_options,
    yaml_setup,
)

START_BASE = datetime(2020, 1, 1, 0, 0, 0, tzinfo=ZoneInfo(key="UTC"))
END_BASE = datetime(2020, 1, 2, 23, 59, 59, tzinfo=ZoneInfo(key="UTC"))
START_ALL_DAY_BASE = date(2020, 1, 1)
END_ALL_DAY_BASE = date(2020, 1, 2)


async def test_get_data(
    hass: HomeAssistant,
    setup_base_integration,
    base_config_entry: MS365MockConfigEntry,
    entity_registry: er.EntityRegistry,
) -> None:
    """Test get data."""
    logging.disable(logging.WARNING)
    entities = er.async_entries_for_config_entry(entity_registry, base_config_entry.entry_id)
    assert len(entities) == FULL_INIT_ENTITY_NO

    check_entity_state(hass, "calendar.test_calendar1", "on", _adjust_date(BASE_STATE_CAL1, -1, 0))
    check_entity_state(hass, "calendar.test_calendar2", "off", _adjust_date(BASE_STATE_CAL2, 1, 1))


async def test_one_not_tracked(
    hass: HomeAssistant,
    setup_base_integration,
    base_config_entry: MS365MockConfigEntry,
    entity_registry: er.EntityRegistry,
) -> None:
    """Test one calendar not tracked."""

    await update_options(hass, base_config_entry)

    entities = er.async_entries_for_config_entry(entity_registry, base_config_entry.entry_id)
    await hass.async_block_till_done()
    assert len(entities) == 1


async def test_perms_error(
    hass: HomeAssistant,
    setup_base_integration,
    base_config_entry: MS365MockConfigEntry,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Test permissions error."""

    with patch(
        f"custom_components.{DOMAIN}.integration.sync.api.MS365CalendarService.async_calendar_init",
        side_effect=HTTPError(),
    ):
        await update_options(hass, base_config_entry)
        await hass.async_block_till_done()

    assert "No permission for calendar" in caplog.text


async def test_sync_fetch_error(
    hass: HomeAssistant,
    setup_base_integration,
    caplog: pytest.LogCaptureFixture,
    base_config_entry: MS365MockConfigEntry,
) -> None:
    """Test error fetching data."""
    coordinator = base_config_entry.runtime_data.coordinator[0]
    with patch(
        "O365.calendar.Calendar.get_events",
        side_effect=HTTPError(),
    ):
        await coordinator.async_refresh()
        await hass.async_block_till_done()
    assert "Error syncing calendar events from MS Graph" in caplog.text


@pytest.mark.parametrize("base_config_entry", [{"work_location": True}], indirect=True)
async def test_work_location_calendar(
    hass: HomeAssistant,
    requests_mock: Mocker,
    base_token,
    base_config_entry: MS365MockConfigEntry,
    entity_registry: er.EntityRegistry,
) -> None:
    """Test work-location calendar is created and populated."""
    MS365MOCKS.standard_mocks(requests_mock)
    base_config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(base_config_entry.entry_id)
    await hass.async_block_till_done()

    state = hass.states.get("calendar.test_worklocation")
    assert state is not None
    assert state.attributes["friendly_name"] == "Work Location"
    # The entity data only covers the next 24 hours, so tomorrow's event may fall outside it
    assert state.attributes["data"][0]["summary"] == "Work location: Main Office"
    assert (
        entity_registry.async_get("calendar.test_worklocation").unique_id
        == "__work_location___test_WorkLocation"
    )
    today_location = hass.states.get("sensor.test_worklocation_today_location")
    tomorrow_location = hass.states.get("sensor.test_worklocation_tomorrow_location")
    office_today = hass.states.get("binary_sensor.test_worklocation_office_today")
    office_tomorrow = hass.states.get("binary_sensor.test_worklocation_office_tomorrow")

    assert today_location is not None
    assert tomorrow_location is not None
    assert office_today is not None
    assert office_tomorrow is not None
    assert today_location.state == "office"
    assert tomorrow_location.state == "remote"
    assert office_today.state == "on"
    assert office_tomorrow.state == "off"


async def test_get_events_fetch_error(
    hass: HomeAssistant,
    setup_base_integration,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Test get events inside range - HA Service."""
    calendar_name = "calendar.test_calendar1"
    start_date = dt_util.utcnow() + timedelta(hours=-1440)
    end_date = dt_util.utcnow() + timedelta(hours=1440)
    with patch(
        "O365.calendar.Calendar.get_events",
        side_effect=HTTPError(),
    ):
        await hass.services.async_call(
            CALENDAR_DOMAIN,
            SERVICE_GET_EVENTS,
            {
                "entity_id": calendar_name,
                "start_date_time": start_date.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "end_date_time": end_date.strftime("%Y-%m-%dT%H:%M:%SZ"),
            },
            blocking=True,
            return_response=True,
        )
    assert "Error getting calendar event range" in caplog.text

    with patch(
        "O365.calendar.Calendar.get_events",
        side_effect=HTTPError(),
    ):
        await hass.services.async_call(
            CALENDAR_DOMAIN,
            SERVICE_GET_EVENTS,
            {
                "entity_id": calendar_name,
                "start_date_time": start_date.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "end_date_time": end_date.strftime("%Y-%m-%dT%H:%M:%SZ"),
            },
            blocking=True,
            return_response=True,
        )
    assert "Repeat error - Error getting calendar event range" in caplog.text


async def test_get_calendar_error(
    hass: HomeAssistant,
    requests_mock: Mocker,
    base_token,
    caplog: pytest.LogCaptureFixture,
    base_config_entry: MS365MockConfigEntry,
) -> None:
    """Test error when getting calendar."""
    MS365MOCKS.standard_mocks(requests_mock)

    base_config_entry.add_to_hass(hass)
    with patch(
        "O365.calendar.Schedule.get_calendar",
        side_effect=HTTPError(),
    ):
        await hass.config_entries.async_setup(base_config_entry.entry_id)
        await hass.async_block_till_done()

    assert "Error getting calendar" in caplog.text


async def test_no_events(
    hass: HomeAssistant,
    requests_mock: Mocker,
    base_token,
    base_config_entry: MS365MockConfigEntry,
) -> None:
    """Test calendar with no events."""
    MS365MOCKS.no_events_mocks(requests_mock)

    base_config_entry.add_to_hass(hass)

    await hass.config_entries.async_setup(base_config_entry.entry_id)
    await hass.async_block_till_done()

    check_entity_state(hass, "calendar.test_calendar1", "off", data_length=0)


async def test_filter_events(
    tmp_path,
    hass: HomeAssistant,
    requests_mock: Mocker,
    base_token,
    base_config_entry: MS365MockConfigEntry,
) -> None:
    """Test filtering of events."""
    MS365MOCKS.standard_mocks(requests_mock)
    yaml_setup(tmp_path, "ms365_calendars_exclude")

    base_config_entry.add_to_hass(hass)

    await hass.config_entries.async_setup(base_config_entry.entry_id)
    await hass.async_block_till_done()

    check_entity_state(hass, "calendar.test_calendar1", "on", data_length=1)


async def test_search_events(
    tmp_path,
    hass: HomeAssistant,
    requests_mock: Mocker,
    base_token,
    base_config_entry: MS365MockConfigEntry,
) -> None:
    """Test searching for events."""
    MS365MOCKS.standard_mocks(requests_mock)
    yaml_setup(tmp_path, "ms365_calendars_search")

    base_config_entry.add_to_hass(hass)
    with patch("O365.calendar.Calendar.get_events"):
        await hass.config_entries.async_setup(base_config_entry.entry_id)
    await hass.async_block_till_done()

    # assert get_events.called
    # assert "contains(subject, 'event 1')" in str(get_events.call_args_list)


async def test_sensitivity_exclude(
    tmp_path,
    hass: HomeAssistant,
    requests_mock: Mocker,
    base_token,
    base_config_entry: MS365MockConfigEntry,
) -> None:
    """Test filtering on sensitivity."""

    MS365MOCKS.standard_mocks(requests_mock)
    yaml_setup(tmp_path, "ms365_calendars_sensitivity")

    base_config_entry.add_to_hass(hass)

    with patch("O365.calendar.Calendar.get_events"):
        await hass.config_entries.async_setup(base_config_entry.entry_id)
    await hass.async_block_till_done()

    # assert get_events.called
    # assert "sensitivity ne 'private'" in str(get_events.call_args_list)


@pytest.mark.parametrize("setup_base_integration", [{"method_name": "all_day_event_mocks"}], indirect=True)
async def test_all_day_event(
    hass: HomeAssistant,
    setup_base_integration,
    base_config_entry: MS365MockConfigEntry,
) -> None:
    """Test all day event."""
    check_entity_state(hass, "calendar.test_calendar1", "on", attributes={"message": "Test all day"})


@pytest.mark.parametrize("setup_base_integration", [{"method_name": "started_event_mocks"}], indirect=True)
async def test_started_event(
    hass: HomeAssistant,
    setup_base_integration,
    base_config_entry: MS365MockConfigEntry,
) -> None:
    """Test started event."""

    check_entity_state(hass, "calendar.test_calendar1", "on", attributes={"message": "Test started"})


@pytest.mark.parametrize(
    "setup_base_integration",
    [{"method_name": "not_started_event_mocks"}],
    indirect=True,
)
async def test_not_started_event(
    hass: HomeAssistant,
    setup_base_integration,
    base_config_entry: MS365MockConfigEntry,
) -> None:
    """Test not started event - only non-all day event."""

    check_entity_state(
        hass,
        "calendar.test_calendar1",
        "off",
        attributes={"message": "Test not started"},
    )


@pytest.mark.parametrize(
    "setup_base_integration",
    [{"method_name": "not_started_event_all_day_mocks"}],
    indirect=True,
)
async def test_not_started_event_all_day_event(
    hass: HomeAssistant,
    setup_base_integration,
    base_config_entry: MS365MockConfigEntry,
) -> None:
    """Test not started event - non-all day event with all day as well."""

    check_entity_state(
        hass,
        "calendar.test_calendar1",
        "off",
        attributes={"message": "Test not started - not all day event"},
    )


@pytest.mark.parametrize(
    "setup_base_integration",
    [{"method_name": "not_started_event_all_day_mocks2"}],
    indirect=True,
)
async def test_not_started_event_all_day_event2(
    hass: HomeAssistant,
    setup_base_integration,
    base_config_entry: MS365MockConfigEntry,
) -> None:
    """Test not started event - only all day event."""

    check_entity_state(
        hass,
        "calendar.test_calendar1",
        "off",
        attributes={"message": "Test not started - all day event"},
    )


async def test_search_with_quote(
    tmp_path,
    hass: HomeAssistant,
    requests_mock: Mocker,
    base_token,
    base_config_entry: MS365MockConfigEntry,
) -> None:
    """Test searching for text with a quote in it."""
    MS365MOCKS.standard_mocks(requests_mock)
    yaml_setup(tmp_path, "ms365_calendars_search_quote")

    base_config_entry.add_to_hass(hass)
    with patch("O365.calendar.Calendar.get_events") as get_events:
        await hass.config_entries.async_setup(base_config_entry.entry_id)
        await hass.async_block_till_done()

    filters = [call.kwargs["query"].as_params().get("$filter", "") for call in get_events.call_args_list]
    assert any("contains(subject, 'Mum''s birthday')" in item for item in filters)


async def test_exclude_plain_text(
    tmp_path,
    hass: HomeAssistant,
    requests_mock: Mocker,
    base_token,
    base_config_entry: MS365MockConfigEntry,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Test an exclude that is not a valid regex, with an event without a title."""
    MS365MOCKS.standard_mocks(requests_mock)
    mock_call(
        requests_mock,
        URL.CALENDARS,
        "calendar1_calendar_view_exclude",
        "calendar1/calendarView",
        start=(utcnow() - timedelta(days=1)).strftime("%Y-%m-%d"),
        end=(utcnow() + timedelta(days=1)).strftime("%Y-%m-%d"),
    )

    yaml_setup(tmp_path, "ms365_calendars_exclude_text")
    # yaml_setup(tmp_path, "ms365_calendars_exclude")

    base_config_entry.add_to_hass(hass)

    await hass.config_entries.async_setup(base_config_entry.entry_id)
    await hass.async_block_till_done()

    check_entity_state(hass, "calendar.test_calendar1", "on", data_length=2)


async def test_first_sync_error(
    hass: HomeAssistant,
    requests_mock: Mocker,
    base_token,
    base_config_entry: MS365MockConfigEntry,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Test an unexpected error on the first sync makes the calendar unavailable."""
    MS365MOCKS.standard_mocks(requests_mock)

    base_config_entry.add_to_hass(hass)
    with patch("O365.calendar.Calendar.get_events", side_effect=ReadTimeout()):
        await hass.config_entries.async_setup(base_config_entry.entry_id)
        await hass.async_block_till_done()

    check_entity_state(hass, "calendar.test_calendar1", "unavailable")

    assert "No current event found for group:calendar2" in caplog.text


@pytest.mark.parametrize("setup_base_integration", [{"method_name": "location_event_mocks"}], indirect=True)
async def test_locations(
    hass: HomeAssistant,
    requests_mock: Mocker,
    setup_base_integration,
) -> None:
    """Test the data attribute has the address, coordinates, room and each place."""
    data = hass.states.get("calendar.test_calendar1").attributes["data"]
    assert location_fields(data) == LOCATION_STATE

    # MS Graph only sends the places of an event when asked for them
    calendar_view = next(request for request in requests_mock.request_history if "calendarview" in request.url.lower())
    assert "locations" in calendar_view.qs["$select"][0].split(",")


@pytest.mark.parametrize("setup_base_integration", [{"method_name": "meeting_event_mocks"}], indirect=True)
async def test_meeting_links(
    hass: HomeAssistant,
    requests_mock: Mocker,
    setup_base_integration,
) -> None:
    """Test the data attribute has the join link of each meeting and the web link."""
    data = hass.states.get("calendar.test_calendar1").attributes["data"]
    assert meeting_fields(data) == MEETING_STATE

    # MS Graph only sends the online meeting and web link when asked for them
    calendar_view = next(request for request in requests_mock.request_history if "calendarview" in request.url.lower())
    assert {
        "isonlinemeeting",
        "onlinemeetingprovider",
        "onlinemeeting",
        "weblink",
    } <= set(calendar_view.qs["$select"][0].split(","))


def _adjust_date(data, adddays_start=0, adddays_end=0):
    new_data = deepcopy(data)
    start = (utcnow() + timedelta(days=adddays_start)).replace(hour=0, minute=0, second=0, microsecond=0)
    end = (utcnow() + timedelta(days=1 + adddays_end)).replace(hour=23, minute=59, second=59, microsecond=0)
    start_all_day = start.date()
    end_all_day = end.date()
    for item in new_data:
        if item["start"] == START_BASE:
            item["start"] = start
        if item["end"] == END_BASE:
            item["end"] = end
        if item["start"] == START_ALL_DAY_BASE:
            item["start"] = start_all_day
        if item["end"] == END_ALL_DAY_BASE:
            item["end"] = end_all_day

    return new_data
