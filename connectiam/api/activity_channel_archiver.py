import frappe
from frappe import _
from datetime import datetime, timedelta, date
from frappe.utils import get_datetime

# Reuse occurrence expansion from calendar API
from connectiam.api.calendar_api import _generate_occurrences_for_activity as generate_activity_occurrences


ACTIVITY_FIELDS = [
    "name",
    "activity_title",
    "activity_description",
    "activity_start",
    "activity_end",
    "repeat_activity",
    "repeat__on",
    "repeat_till",
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
    "raven_channel",
    "archival_warning_sent",
    "archived_in_raven",
]


def _get_bot_user() -> str | None:
    try:
        return frappe.db.get_single_value("Connectiam Global Settings", "bot_user")
    except Exception:
        return None


def _get_last_occurrence_end(activity) -> datetime | None:
    """Return the datetime from which the archival timer should start.

    Rules:
    - Non-repeating: use the activity_end (or activity_start if end missing).
    - Repeats without repeat_till (infinite): return None → never archive.
    - Repeats with repeat_till: start archival at repeat_till combined with the
      activity's end time-of-day (or start time if end missing). This ensures we
      never archive before the configured repeat period end date, even if the
      last scheduled occurrence happens before that date.
    """
    # One-off
    if not activity.get("repeat_activity"):
        start_dt: datetime | None = activity.get("activity_start")
        end_dt: datetime | None = activity.get("activity_end") or start_dt
        return end_dt

    # Repeats forever? repeat_till empty means ignore per requirements
    if not activity.get("repeat_till"):
        return None
    # Anchor archival to repeat_till date at the event's typical end time-of-day.
    repeat_till: date = activity.get("repeat_till")
    start_dt: datetime | None = activity.get("activity_start")
    end_dt: datetime | None = activity.get("activity_end") or start_dt
    if not end_dt:
        # Fallback to midnight at repeat_till if no timing info is present
        return get_datetime(repeat_till)
    # Combine repeat_till date with the event's end time-of-day
    return datetime.combine(repeat_till, end_dt.time())


def _send_channel_warning(channel_id: str, message_text: str) -> None:
    """Send the archival warning message to the given Raven channel.

    Keep it minimal and mirror patterns that work elsewhere: send plain text.
    """
    from raven.api.raven_message import send_message
    send_message(channel_id=channel_id, text=message_text)


def _format_warning_message(activity_title: str) -> str:
    # Build message using smaller translated chunks for better i18n
    header = _("The activity") + f" {activity_title} " + _("is now over.")
    footer = _("This channel will be archived in 24 hours.")
    return f"ℹ️ {header}\n\n{footer}"


def _mark_channel_archived(channel_id: str) -> None:
    # set is_archived = 1 with permission bypass
    frappe.db.set_value("Raven Channel", channel_id, "is_archived", 1, update_modified=True)


def _iter_candidate_activities():
    """Yield all activities that have a raven channel."""
    activities = frappe.get_all(
        "Activity",
        fields=ACTIVITY_FIELDS,
        filters={
            "raven_channel": ["is", "set"],
            "archived_in_raven": 0,
        },
    )
    for a in activities:
        yield a


def process_activity_channels_archival():
    """Scheduled task (via hooks). Enqueue the archival processor job.
    """
    frappe.enqueue(
        "connectiam.api.activity_channel_archiver._process_activity_channels_archival_job",
        queue="long",
        timeout=600,
        event='_process_activity_channels_archival_job'
    )


def _process_activity_channels_archival_job():
    """Background job that processes Raven channel archival for activities."""
    bot_user = _get_bot_user()
    if not bot_user:
        return

    now = get_datetime()
    current_user = frappe.session.user
    current_lang = frappe.local.lang
    try:
       

        for activity in _iter_candidate_activities():
            try:
                channel_id: str | None = activity.get("raven_channel")
                if not channel_id:
                    continue

                # Skip already archived channels; sync Activity flag if needed
                is_archived = frappe.get_cached_value("Raven Channel", channel_id, "is_archived")
                if is_archived:
                    if not activity.get("archived_in_raven"):
                        frappe.db.set_value("Activity", activity.name, "archived_in_raven", 1, update_modified=True)
                        frappe.db.commit()
                    continue

                last_end = _get_last_occurrence_end(activity)
                if not last_end:
                    # repeats forever or cannot determine -> skip
                    continue

                age = now - last_end
                if age < timedelta(hours=24):
                    # not yet 24h since end
                    continue

                warning_sent = bool(activity.get("archival_warning_sent"))
               
                # If the activity ended more than 24h ago and warning not sent -> send warning
                if not warning_sent and age >= timedelta(hours=24):
                    frappe.local.lang = "es"
                    frappe.set_user(bot_user)
                    message_text = _format_warning_message(activity.activity_title)
                    _send_channel_warning(channel_id, message_text)
                    frappe.db.set_value("Activity", activity.name, "archival_warning_sent", 1, update_modified=True)
                    frappe.db.commit()
                    continue
                # If warning has been sent and 48h have passed -> archive the channel
                elif warning_sent and age >= timedelta(hours=48):
                    _mark_channel_archived(channel_id)
                    frappe.db.set_value("Activity", activity.name, "archived_in_raven", 1, update_modified=True)
                    frappe.db.commit()
            except Exception as e:
                continue
                # continue with next
    finally:
        try:
            frappe.set_user(current_user)
            frappe.local.lang = current_lang
        except Exception:
            pass


