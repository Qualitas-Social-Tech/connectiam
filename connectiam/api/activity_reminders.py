import frappe
from frappe import _
from datetime import datetime, timedelta
from frappe.utils import get_datetime, format_date, get_weekday

# Use the existing occurrence generator used by the calendar
from connectiam.api.calendar_api import _generate_occurrences_for_activity as generate_activity_occurrences


REMINDER_JSON_TYPE = "activity_reminder"

# Fields needed to expand occurrences and send messages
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
]


def _get_bot_user() -> str | None:
	try:
		return frappe.db.get_single_value("Connectiam Global Settings", "bot_user")
	except Exception as e:
		frappe.log_error(f"Error getting bot_user: {str(e)}", "Activity Reminders")
		return None


def _build_reminder_key(activity_name: str, occurrence_start: datetime) -> str:
	return f"activity:{activity_name}|start:{occurrence_start.isoformat()}"


def _already_sent_to_channel(channel_id: str, reminder_key: str) -> bool:
	try:
		# Look for any Raven Message with this reminder key in its json payload
		matches = frappe.db.get_all(
			"Raven Message",
			filters=[
				["Raven Message", "channel_id", "=", channel_id],
				["Raven Message", "json", "like", f"%{reminder_key}%"],
			],
			fields=["name"],
			limit=1,
		)
		return bool(matches)
	except Exception as e:
		frappe.log_error(f"Error checking existing reminder for {reminder_key}: {str(e)}", "Activity Reminders")
		return False


def _format_reminder_message(activity, occ_start: datetime, now: datetime) -> str:
	weekday_name = get_weekday(occ_start)
	formatted_date = format_date(occ_start, "dd/MM/yyyy")
	formatted_time = occ_start.strftime("%H:%M")

	# Determine if it's today or tomorrow
	hours_until = (occ_start - now).total_seconds() / 3600
	if hours_until <= 24:
		time_reference = _("tomorrow") if hours_until > 12 else _("today")
	else:
		time_reference = _("soon")

	return _(
		"⏰ Activity Reminder!\n\n📅 <b>{title}</b> is starting {time_reference}!\n\n🗓️ <b>Date:</b> {weekday}, {date}\n⏱️ <b>Time:</b> {time}\n\n📝 <b>Description:</b>\n{description}\n\nDon't forget to attend! See you there! 👋"
	).format(
		title=activity.activity_title,
		time_reference=time_reference,
		weekday=_(weekday_name),
		date=formatted_date,
		time=formatted_time,
		description=activity.activity_description or _("No description provided"),
	)


def _iter_upcoming_occurrences(activity, now: datetime, window_hours: int = 24):
	"""Yield occurrence start datetimes in [now, now + window_hours]."""
	window_end_dt = now + timedelta(hours=window_hours)
	window_start_date = now.date()
	window_end_date = window_end_dt.date()

	# Expand occurrences over a date window, then filter precisely by datetime
	occurrences = generate_activity_occurrences(activity, window_start_date, window_end_date)
	for occ_start, _ in occurrences:
		if occ_start >= now and occ_start <= window_end_dt:
			yield occ_start


def _get_candidate_activities(now: datetime, within_hours: int = 24):
	"""Return activities that could have an occurrence within the next window.

	Strategy:
	- One-off activities: activity_start in [now, now+window]
	- Repeating activities: all with a raven_channel (occurrence expansion will filter)
	"""
	window_end = now + timedelta(hours=within_hours)

	# One-off
	non_repeat = frappe.get_list(
		"Activity",
		fields=ACTIVITY_FIELDS,
		filters={
			"repeat_activity": 0,
			"activity_start": ["between", [now, window_end]],
		},
	)

	# Repeating
	repeat = frappe.get_list(
		"Activity",
		fields=ACTIVITY_FIELDS,
		filters={
			"repeat_activity": 1,
		},
	)

	# Combine and keep only those with a channel
	candidates = [a for a in [*non_repeat, *repeat] if a.get("raven_channel")]
	return candidates


def send_activity_reminders():
	"""
	Scheduled function that runs hourly to send reminders for activity occurrences
	(appointments) starting within 24 hours to their respective Raven channels.
	"""
	try:
		bot_user = _get_bot_user()
		if not bot_user:
			frappe.log_error("No bot_user configured in Connectiam Global Settings", "Activity Reminders")
			return

		now = get_datetime()

		# Store context to restore later
		current_user = frappe.session.user
		current_lang = frappe.local.lang

		try:
			# Force language to Spanish
			frappe.local.lang = "es"

			from raven.api.raven_message import send_message

			activities = _get_candidate_activities(now, within_hours=24)
			if not activities:
				return

			# Impersonate bot for the entire send loop
			frappe.set_user(bot_user)

			for activity in activities:
				try:
					for occ_start in _iter_upcoming_occurrences(activity, now, window_hours=24):
						reminder_key = _build_reminder_key(activity.name, occ_start)
						channel_id = activity.raven_channel
						if not channel_id:
							continue

						# Skip if already sent for this occurrence
						if _already_sent_to_channel(channel_id, reminder_key):
							continue

						message_text = _format_reminder_message(activity, occ_start, now)
						json_payload = {
							"type": REMINDER_JSON_TYPE,
							"activity": activity.name,
							"occurrence_start": occ_start.isoformat(),
							"reminder_key": reminder_key,
						}

						# Send message
						send_message(channel_id=channel_id, text=message_text, is_reply=False, json_content=json_payload)
						frappe.db.commit()

						frappe.log_error(
							f"Sent activity reminder for {activity.name} occurrence {occ_start.isoformat()} to channel {channel_id}",
							"Activity Reminder Success",
						)
				except Exception as e:
					frappe.log_error(
						f"Error processing reminders for activity {activity.name}: {str(e)}",
						"Activity Reminder Error",
					)

		finally:
			# Restore original user and language
			frappe.set_user(current_user)
			frappe.local.lang = current_lang

	except Exception as e:
		frappe.log_error(
			f"Error in send_activity_reminders: {str(e)}",
			"Activity Reminders Error",
		) 