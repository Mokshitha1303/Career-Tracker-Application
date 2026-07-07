import uuid
from datetime import datetime, timedelta, time, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from icalendar import Calendar, Event, Timezone

DEFAULT_DURATION = timedelta(hours=1)


def generate_ics(application, round, tz_name):
    """Build an RFC 5545-compliant iCalendar (.ics) file for one interview round.

    The event times are emitted as timezone-aware values qualified with a TZID,
    accompanied by a matching VTIMEZONE block. `tz_name` is an IANA zone name
    (e.g. "America/Phoenix") sourced from the user's profile — never hardcoded.
    """
    try:
        tz = ZoneInfo(tz_name)
    except (ZoneInfoNotFoundError, ValueError, TypeError):
        tz = ZoneInfo("UTC")
        tz_name = "UTC"

    # Parse the stored "HH:MM" time, falling back to 9am if it's missing/invalid.
    try:
        parsed_time = datetime.strptime(round.time or "09:00", "%H:%M").time()
    except ValueError:
        parsed_time = time(9, 0)

    start = datetime.combine(round.date, parsed_time, tzinfo=tz)
    end = start + DEFAULT_DURATION

    cal = Calendar()
    cal.add("prodid", "-//Career Tracker//EN")
    cal.add("version", "2.0")
    cal.add("calscale", "GREGORIAN")
    cal.add("method", "PUBLISH")

    # VTIMEZONE block describing the zone the event times are expressed in.
    cal.add_component(Timezone.from_tzid(tz_name))

    event = Event()
    event.add("uid", str(uuid.uuid4()))
    event.add("dtstamp", datetime.now(timezone.utc))  # UTC -> emitted with Z suffix
    event.add("dtstart", start)                        # tz-aware -> DTSTART;TZID=...
    event.add("dtend", end)
    event.add("summary", f"{application.company} - {round.round_name}")

    description_lines = [f"Role: {application.role}"]
    if round.format:
        description_lines.append(f"Format: {round.format}")
    if round.interviewer:
        description_lines.append(f"Interviewer: {round.interviewer}")
    if round.prep_notes:
        description_lines.append(f"Prep Notes: {round.prep_notes}")
    event.add("description", "\n".join(description_lines))

    if round.format:
        event.add("location", round.format)
    event.add("status", "CONFIRMED")

    cal.add_component(event)

    # icalendar emits CRLF line endings and escapes special characters itself.
    return cal.to_ical()
