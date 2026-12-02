"""Calendar utilities processes."""

from datetime import datetime
import logging
import warnings

from bs4 import BeautifulSoup, MarkupResemblesLocatorWarning
from dateutil import parser

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util, slugify
from O365.calendar import Attendee  # pylint: disable=no-name-in-module)

from ..classes.config_entry import MS365ConfigEntry
from ..const import CONF_ENTITY_NAME
from .const_integration import (
    ATTR_ATTENDEES,
    ATTR_BODY,
    ATTR_BODY_IS_TEXT,
    ATTR_CATEGORIES,
    ATTR_END,
    ATTR_IS_ALL_DAY,
    ATTR_IS_REMINDER_ON,
    ATTR_LOCATION,
    ATTR_REMIND_BEFORE_MINUTES,
    ATTR_RRULE,
    ATTR_SENSITIVITY,
    ATTR_SHOW_AS,
    ATTR_START,
    ATTR_SUBJECT,
    CALENDAR_ENTITY_ID_FORMAT,
    CONF_DEVICE_ID,
    DAYS,
    DOMAIN,
    INDEXES,
    LOCATION_ADDRESS,
)

_LOGGER = logging.getLogger(__name__)
warnings.filterwarnings("ignore", category=MarkupResemblesLocatorWarning)


def clean_html(html):
    """Clean the HTML."""
    soup = BeautifulSoup(html, features="html.parser")
    if body := soup.find("body"):
        # get text
        text = body.get_text()

        # break into lines and remove leading and trailing space on each
        lines = (line.strip() for line in text.splitlines())
        # break multi-headlines into a line each
        chunks = (phrase.strip() for line in lines for phrase in line.split("  "))
        # drop blank lines
        text = "\n".join(chunk for chunk in chunks if chunk)
        return text.replace("\xa0", " ")

    return html


def format_event_data(event):
    """Format the event data."""
    attendees_obj = getattr(event, "attendees", None)
    attendees = (
        attendees_obj._Attendees__attendees  # noqa: SLF001
        if attendees_obj is not None
        and hasattr(attendees_obj, "_Attendees__attendees")
        else []
    )
    location = getattr(event, "location", {})
    if isinstance(location, dict):
        location_name = location.get("displayName")
    else:
        location_name = location
    sensitivity = getattr(event, "sensitivity", None)
    sensitivity_name = (
        sensitivity.name
        if sensitivity is not None and hasattr(sensitivity, "name")
        else sensitivity
    )
    show_as = getattr(event, "show_as", None)
    show_as_name = show_as.name if show_as is not None and hasattr(show_as, "name") else show_as
    organizer = getattr(event, "organizer", None)
    organizer_address = (
        organizer.address
        if organizer is not None and hasattr(organizer, "address")
        else None
    )
    work_location_type = getattr(event, "work_location_type", None)
    data = {
        "summary": event.subject,
        "start": get_hass_date(event.start, event.is_all_day),
        "end": get_hass_date(get_end_date(event), event.is_all_day),
        "all_day": event.is_all_day,
        "description": clean_html(getattr(event, "body", "")),
        "location": location_name,
        "locations": _locations(getattr(event, "locations", [])),
        "online_meeting": _online_meeting(event),
        "categories": getattr(event, "categories", []),
        "sensitivity": sensitivity_name,
        "show_as": show_as_name,
        "reminder": {
            "minutes": getattr(event, "remind_before_minutes", 0),
            "is_on": getattr(event, "is_reminder_on", False),
        },
        "organizer": organizer_address,
        "attendees": [
            {
                "email": x.address,
                "type": x.attendee_type.value,
                "status": x.response_status.status.value
                if x.response_status.status
                else None,
            }
            for x in attendees
        ],
        "uid": getattr(event, "object_id", None),
        "web_link": getattr(event, "web_link", None),
    }
    # Leave out the places and the online meeting when the event has none
    for key in ("locations", "online_meeting"):
        if not data[key]:
            del data[key]
    if work_location_type:
        data["work_location_type"] = work_location_type
    return data


def _location_address(address):
    return {
        key: address[graph_key]
        for key, graph_key in LOCATION_ADDRESS.items()
        if address.get(graph_key)
    }


def _location_coordinates(coordinates):
    latitude = coordinates.get("latitude")
    longitude = coordinates.get("longitude")
    # A place without coordinates can come with 0, 0, which is not a real place
    if latitude is None or longitude is None or latitude == longitude == 0:
        return None
    return {"latitude": latitude, "longitude": longitude}


def _locations(locations):
    """Get each place of the event, one item for an event in one place."""
    return [_location(place) for place in locations or []]


def _location(place):
    """Get the name of a place and what MS Graph has on it, leaving out empty parts."""
    details = {
        "type": place.get("locationType"),
        "address": _location_address(place.get("address", {})),
        "coordinates": _location_coordinates(place.get("coordinates", {})),
        "email": place.get("locationEmailAddress"),
        "uri": place.get("locationUri"),
    }
    return {
        "name": place.get("displayName", ""),
        **{key: value for key, value in details.items() if value},
    }


def _online_meeting(event):
    """Get the service of an online meeting, such as Teams, and the link to join it."""
    if not getattr(event, "is_online_meeting", False):
        return None
    # MS Graph leaves onlineMeeting null until it has set the meeting up
    online_meeting = getattr(event, "online_meeting", None)
    join_url = (online_meeting or {}).get("joinUrl")
    # MS Graph says unknown for a service it does not name, and O365 has no value
    # for a service it does not know
    provider = getattr(
        getattr(event, "online_meeting_provider", None), "value", "unknown"
    )
    return {
        "provider": None if provider == "unknown" else provider,
        "join_url": join_url,
    }


def get_hass_date(obj, is_all_day):
    """Get the date."""
    return obj if isinstance(obj, datetime) and not is_all_day else obj.date()


def get_end_date(obj):
    """Get the end date."""
    return obj.end


def get_start_date(obj):
    """Get the start date."""
    return obj.start


def add_call_data_to_event(event, subject, start, end, **kwargs):
    """Add the call data."""
    _add_attribute(event, ATTR_SUBJECT, subject)
    _add_body(event, kwargs.get(ATTR_BODY), kwargs.get(ATTR_BODY_IS_TEXT, False))
    _add_location(event, kwargs.get(ATTR_LOCATION))
    _add_attribute(event, ATTR_CATEGORIES, kwargs.get(ATTR_CATEGORIES))
    _add_attribute(event, ATTR_SHOW_AS, kwargs.get(ATTR_SHOW_AS))
    _add_attribute(event, ATTR_START, start)
    _add_attribute(event, ATTR_END, end)
    _add_attribute(event, ATTR_IS_REMINDER_ON, kwargs.get(ATTR_IS_REMINDER_ON))
    if event.is_reminder_on:
        _add_attribute(
            event, ATTR_REMIND_BEFORE_MINUTES, kwargs.get(ATTR_REMIND_BEFORE_MINUTES)
        )
    _add_attribute(event, ATTR_SENSITIVITY, kwargs.get(ATTR_SENSITIVITY))
    _add_attendees(kwargs.get(ATTR_ATTENDEES), event)
    _add_all_day(kwargs.get(ATTR_IS_ALL_DAY), event)

    if kwargs.get(ATTR_RRULE):
        _rrule_processing(event, kwargs[ATTR_RRULE])
    return event


def _add_attribute(event, name, value):

    if value is not None:
        setattr(event, name, value)


def _add_attendees(attendees, event):
    if attendees:
        event.attendees.clear()
        event.attendees.add(
            [
                Attendee(x["email"], attendee_type=x["type"], event=event)
                for x in attendees
            ]
        )


def _add_all_day(is_all_day, event):
    if is_all_day is not None:
        event.is_all_day = is_all_day
        if event.is_all_day:
            event.start = datetime(
                event.start.year,
                event.start.month,
                event.start.day,
                0,
                0,
                0,
                tzinfo=dt_util.DEFAULT_TIME_ZONE,
            )
            event.end = datetime(
                event.end.year,
                event.end.month,
                event.end.day,
                0,
                0,
                0,
                tzinfo=dt_util.DEFAULT_TIME_ZONE,
            )


def _add_body(event, body, body_is_text):
    if body is None:
        return
    if body_is_text:
        # The HA calendar only has the text from clean_html, so writing it back
        # unchanged would replace the HTML body and lose its links and formatting
        if is_unchanged_text(body, event.body):
            return
        event.body_type = "text"
    event.body = body


def _add_location(
    event,
    location,
):
    # Only a name can be given, and Graph replaces the whole location (and any other
    # locations, such as a room) when it is set, so an unchanged name is not sent
    if location is not None and location != event.location.get("displayName"):
        event.location = location


def _rrule_processing(event, rrule):
    rules = {}
    for item in rrule.split(";"):
        keys = item.split("=")
        rules[keys[0]] = keys[1]

    kwargs = {"start": event.start}
    if "COUNT" in rules:
        kwargs["occurrences"] = int(rules["COUNT"])
    if "UNTIL" in rules:
        end = parser.parse(rules["UNTIL"])
        kwargs["end"] = end.replace(tzinfo=event.start.tzinfo)
    interval = int(rules["INTERVAL"]) if "INTERVAL" in rules else 1

    if rules.get("BYMONTHDAY") == "-1":
        kwargs["days_of_week"] = list(DAYS.values())
        kwargs["index"] = "last"

    if "BYDAY" in rules:
        days, index = _process_byday(rules["BYDAY"])
        kwargs["days_of_week"] = days
        if index:
            kwargs["index"] = index

    if rules["FREQ"] == "YEARLY":
        kwargs["day_of_month"] = event.start.day
        event.recurrence.set_yearly(interval, event.start.month, **kwargs)

    if rules["FREQ"] == "MONTHLY":
        if "BYDAY" not in rules and rules.get("BYMONTHDAY") != "-1":
            kwargs["day_of_month"] = event.start.day
        event.recurrence.set_monthly(interval, **kwargs)

    if rules["FREQ"] == "WEEKLY":
        kwargs["first_day_of_week"] = "sunday"
        weekday = list(DAYS.values())[kwargs["start"].weekday()]
        kwargs.setdefault("days_of_week", [weekday])
        event.recurrence.set_weekly(interval, **kwargs)

    if rules["FREQ"] == "DAILY":
        event.recurrence.set_daily(interval, **kwargs)


def _process_byday(byday):
    days = []
    for item in byday.split(","):
        if len(item) > 2:
            days.append(DAYS[item[2:4]])
            index = INDEXES[item[:2]]
        else:
            days.append(DAYS[item[:2]])
            index = None
    return days, index


def is_unchanged_text(text, body):
    """Check if text from the HA calendar is just the text of the body."""
    return text is not None and text.strip() == clean_html(body).strip()


def build_calendar_entity_id(device_id, entity_name):
    """Build calendar entity_id."""
    name = f"{entity_name}_{device_id}"
    return CALENDAR_ENTITY_ID_FORMAT.format(slugify(name))


def build_calendar_unique_id(cal_id, entity_name, device_id):
    """Build calendar unique_id."""
    return f"{cal_id}_{entity_name}_{device_id}"


async def async_delete_calendar(
    hass: HomeAssistant, config_entry: MS365ConfigEntry, entity, cal_id
):
    """Delete a calendar."""
    unique_id = build_calendar_unique_id(
        cal_id,
        config_entry.data[CONF_ENTITY_NAME],
        entity[CONF_DEVICE_ID],
    )
    ent_reg = er.async_get(hass)

    if entity_id := ent_reg.async_get_entity_id(Platform.CALENDAR, DOMAIN, unique_id):
        ent_reg.async_remove(entity_id)
