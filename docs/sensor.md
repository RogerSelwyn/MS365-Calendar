---
title: Sensors
nav_order: 8
---

# Sensors
## Calendar Sensor
The status of the calendar sensor indicates (on/off) whether there is an event on at the current time. The `message`, `all_day`, `start_time`, `end_time`, `location`, and `description` attributes provide details of the current or next event. A non-all-day event is favoured over all_day events.

The `data` attribute provides an array of events for the period defined by the `start_offset` and `end_offset` in `ms365_calendars_<entity_name>.yaml`. Individual array elements can be accessed using the template notation `states.calendar.<entity_name>_calendar.attributes.data[0...n]`.

## Work location calendar
When **Enable work location calendar** is enabled for a primary mailbox account, an extra read-only calendar entity is created for Microsoft Graph work-location occurrences (`/me/settings/workHoursAndLocations/occurrencesView`). It exposes office-hours based events with summaries such as `Work location: Office` and normal `start`/`end` times.

This endpoint is currently available only in the Microsoft Graph global cloud. If a non-default country cloud is configured, the work location calendar is not added.

The integration also adds four entities derived from this calendar:
- `sensor.<entity_name>_worklocation_today_location`
- `sensor.<entity_name>_worklocation_tomorrow_location`
- `binary_sensor.<entity_name>_worklocation_office_today`
- `binary_sensor.<entity_name>_worklocation_office_tomorrow`

Each event in `data` also has these read-only fields from MS Graph. What their values mean is in the Microsoft Graph documentation of the [location](https://learn.microsoft.com/en-us/graph/api/resources/location) and [event](https://learn.microsoft.com/en-us/graph/api/resources/event) resources:

- `locations` - each place of the event, one item for an event in one place, with its `name` and MS Graph's `type`, plus the `address`, `coordinates`, `email` and `uri` when they are filled in; left out for an event without a place
- `online_meeting` - the `provider` and `join_url` of an online meeting, such as a Teams meeting; left out for any other event
- `web_link` - the link that opens the event in Outlook on the web
