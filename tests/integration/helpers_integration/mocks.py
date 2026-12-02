"""Mock setup."""

from datetime import timedelta
import re

from ...helpers.utils import load_json, mock_call, utcnow
from ..const_integration import CN21VURL, URL


class MS365Mocks:
    """Standard mocks."""

    def standard_mocks(self, requests_mock):
        """Create the standard mocks."""
        mock_call(requests_mock, URL.OPENID, "openid")
        mock_call(requests_mock, URL.ME, "me")
        mock_call(requests_mock, URL.CALENDARS, "calendars")
        mock_call(requests_mock, URL.CALENDARS, "calendar1", "calendar1")
        mock_call(
            requests_mock,
            URL.CALENDARS,
            "calendar1_calendar_view",
            "calendar1/calendarView",
            start=(utcnow() - timedelta(days=1)).strftime("%Y-%m-%d"),
            end=(utcnow() + timedelta(days=1)).strftime("%Y-%m-%d"),
        )
        mock_call(requests_mock, URL.CALENDARS, "calendar2", "group:calendar2")
        mock_call(requests_mock, URL.GROUP_CALENDARS, "calendar2", "calendar2/calendar")
        mock_call(
            requests_mock,
            URL.GROUP_CALENDARS,
            "calendar2_calendar_view",
            "calendar2/calendar/calendarView",
            start=(utcnow() + timedelta(days=1)).strftime("%Y-%m-%d"),
            end=(utcnow() + timedelta(days=2)).strftime("%Y-%m-%d"),
        )
        mock_call(requests_mock, URL.CALENDARS, "calendar3", "calendar3")
        mock_call(
            requests_mock,
            URL.CALENDARS,
            "calendar3_calendar_view",
            "calendar3/calendarView",
            start=utcnow().strftime("%Y-%m-%d"),
            end=(utcnow() + timedelta(days=1)).strftime("%Y-%m-%d"),
        )
        work_location_data = load_json("O365/work_location_occurrences.json")
        now = utcnow()
        work_location_data = work_location_data.replace(
            "2020-01-01",
            now.strftime("%Y-%m-%d"),
        ).replace(
            "2020-01-02",
            (now + timedelta(days=1)).strftime("%Y-%m-%d"),
        )
        requests_mock.get(
            re.compile(
                rf"{URL.WORK_LOCATION.value}/occurrencesView\(startDateTime='[^']+',endDateTime='[^']+'\)"
            ),
            text=work_location_data,
        )

    def cn21v_mocks(self, requests_mock, tenant_id="common"):
        """Create the standard mocks."""
        mock_call(requests_mock, CN21VURL.DISCOVERY, "discovery")
        # Mock the /common/ openid config with CN21V-specific URLs.
        # MSAL fetches this via the discovery response's tenant_discovery_endpoint.
        openid_data = load_json("O365/openid.json")
        openid_data = openid_data.replace(
            "login.microsoftonline.com",
            "login.partner.microsoftonline.cn",
        )
        url = CN21VURL.OPENID.value.replace("common", tenant_id)
        requests_mock.get(url, text=openid_data)
        mock_call(requests_mock, CN21VURL.ME, "me")
        mock_call(requests_mock, CN21VURL.CALENDARS, "calendars")
        mock_call(requests_mock, CN21VURL.CALENDARS, "calendar1", "calendar1")
        mock_call(requests_mock, CN21VURL.GROUP_CALENDARS, "calendar2", "calendar2/calendar")
        mock_call(requests_mock, CN21VURL.CALENDARS, "calendar3", "calendar3")

    def shared_mocks(self, requests_mock):
        """Create the standard mocks."""
        mock_call(requests_mock, URL.OPENID, "openid")
        mock_call(requests_mock, URL.ME, "me")
        mock_call(requests_mock, URL.SHARED_CALENDARS, "calendars")
        mock_call(requests_mock, URL.SHARED_CALENDARS, "calendar1", "calendar1")
        mock_call(
            requests_mock,
            URL.SHARED_CALENDARS,
            "calendar1_calendar_view",
            "calendar1/calendarView",
            start=utcnow().strftime("%Y-%m-%d"),
            end=(utcnow() + timedelta(days=1)).strftime("%Y-%m-%d"),
        )
        mock_call(requests_mock, URL.CALENDARS, "calendar2", "group:calendar2")
        mock_call(requests_mock, URL.GROUP_CALENDARS, "calendar2", "calendar2/calendar")
        mock_call(
            requests_mock,
            URL.GROUP_CALENDARS,
            "calendar2_calendar_view",
            "calendar2/calendar/calendarView",
        )
        mock_call(requests_mock, URL.SHARED_CALENDARS, "calendar3", "calendar3")
        mock_call(
            requests_mock,
            URL.SHARED_CALENDARS,
            "calendar3_calendar_view",
            "calendar3/calendarView",
            start=utcnow().strftime("%Y-%m-%d"),
            end=(utcnow() + timedelta(days=1)).strftime("%Y-%m-%d"),
        )

    def no_events_mocks(self, requests_mock):
        """Create the standard mocks."""
        _generic_mocks(requests_mock)
        mock_call(
            requests_mock,
            URL.CALENDARS,
            "calendar1_calendar_view_none",
            "calendar1/calendarView",
            start=utcnow().strftime("%Y-%m-%d"),
            end=(utcnow() + timedelta(days=1)).strftime("%Y-%m-%d"),
        )

    def all_day_event_mocks(self, requests_mock):
        """Create the standard mocks."""
        _generic_mocks(requests_mock)
        mock_call(
            requests_mock,
            URL.CALENDARS,
            "calendar1_calendar_view_all_day",
            "calendar1/calendarView",
            start=(utcnow() - timedelta(days=1)).strftime("%Y-%m-%d"),
            end=(utcnow() + timedelta(days=1)).strftime("%Y-%m-%d"),
        )

    def location_event_mocks(self, requests_mock):
        """Create the mocks for events with each kind of location."""
        _generic_mocks(requests_mock)
        mock_call(
            requests_mock,
            URL.CALENDARS,
            "calendar1_calendar_view_locations",
            "calendar1/calendarView",
            start=(utcnow() - timedelta(days=1)).strftime("%Y-%m-%d"),
            end=(utcnow() + timedelta(days=1)).strftime("%Y-%m-%d"),
        )

    def meeting_event_mocks(self, requests_mock):
        """Create the mocks for online meetings and an event that is not one."""
        _generic_mocks(requests_mock)
        mock_call(
            requests_mock,
            URL.CALENDARS,
            "calendar1_calendar_view_meetings",
            "calendar1/calendarView",
            start=(utcnow() - timedelta(days=1)).strftime("%Y-%m-%d"),
            end=(utcnow() + timedelta(days=1)).strftime("%Y-%m-%d"),
        )

    def started_event_mocks(self, requests_mock):
        """Create the standard mocks."""
        _generic_mocks(requests_mock)
        mock_call(
            requests_mock,
            URL.CALENDARS,
            "calendar1_calendar_view_started",
            "calendar1/calendarView",
            start=utcnow().strftime("%Y-%m-%d"),
            end=(utcnow() + timedelta(days=1)).strftime("%Y-%m-%d"),
        )

    def not_started_event_mocks(self, requests_mock):
        """Create the standard mocks."""
        _generic_mocks(requests_mock)
        mock_call(
            requests_mock,
            URL.CALENDARS,
            "calendar1_calendar_view_not_started",
            "calendar1/calendarView",
            start=utcnow().strftime("%Y-%m-%d"),
            end=(utcnow() + timedelta(days=1)).strftime("%Y-%m-%d"),
        )

    def not_started_event_all_day_mocks(self, requests_mock):
        """Create the standard mocks."""
        _generic_mocks(requests_mock)
        mock_call(
            requests_mock,
            URL.CALENDARS,
            "calendar1_calendar_view_not_started_all_day",
            "calendar1/calendarView",
            start=(utcnow() + timedelta(days=1)).strftime("%Y-%m-%d"),
            end=(utcnow() + timedelta(days=2)).strftime("%Y-%m-%d"),
        )

    def not_started_event_all_day_mocks2(self, requests_mock):
        """Create the standard mocks."""
        _generic_mocks(requests_mock)
        mock_call(
            requests_mock,
            URL.CALENDARS,
            "calendar1_calendar_view_not_started_all_day2",
            "calendar1/calendarView",
            start=(utcnow() + timedelta(days=1)).strftime("%Y-%m-%d"),
            end=(utcnow() + timedelta(days=2)).strftime("%Y-%m-%d"),
        )


MS365MOCKS = MS365Mocks()


def _generic_mocks(requests_mock):
    mock_call(requests_mock, URL.OPENID, "openid")
    mock_call(requests_mock, URL.ME, "me")
    mock_call(requests_mock, URL.CALENDARS, "calendars_one")
    mock_call(requests_mock, URL.CALENDARS, "calendar1", "calendar1")
