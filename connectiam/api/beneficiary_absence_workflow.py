import frappe
from frappe import _
from frappe.utils import now_datetime, add_to_date


ABSENCE_POLL_OPTIONS = [
	{"text": "Illness", "value": "Illness"},
	{"text": "Medical appointment", "value": "Medical appointment"},
	{"text": "Vacation", "value": "Vacation"},
	{"text": "Urgent family matter", "value": "Urgent family matter"},
	{"text": "Legal appointments", "value": "Legal appointments"},
	{"text": "Exceptional justified reasons", "value": "Exceptional justified reasons"},
]


def _get_beneficiary_user(beneficiary_name: str) -> str | None:
	if not beneficiary_name:
		return None
	try:
		return frappe.db.get_value("Beneficiary", beneficiary_name, "frappe_user")
	except Exception:
		return None


def _send_absence_poll(ba) -> None:
	"""Send the absence reason poll to the beneficiary via Raven and save poll id/time."""
	try:
		beneficiary_user = _get_beneficiary_user(ba.beneficiary)
		if not beneficiary_user:
			return
		bot_user = frappe.db.get_single_value("Connectiam Global Settings", "bot_user")
		if not bot_user:
			return

		from raven.api.raven_poll import create_interactive_poll
		from raven.api.raven_channel import create_direct_message_channel

		current_user = frappe.session.user
		current_lang = frappe.local.lang
		try:
			# Use beneficiary language for the question
			beneficiary_lang = frappe.get_cached_value("User", beneficiary_user, "language")
			if beneficiary_lang:
				frappe.local.lang = beneficiary_lang
			# Get activity title for context
			activity_title = ba.activity
			try:
				if ba.activity and frappe.db.exists("Activity", ba.activity):
					activity_doc = frappe.get_doc("Activity", ba.activity)
					if getattr(activity_doc, "activity_title", None):
						activity_title = activity_doc.activity_title
			except Exception:
				pass
			# Build question with per-part translations
			q1 = _("You were marked as Absent for")
			q2 = _("What was the reason?")
			question = f"{q1} {activity_title}. {q2}"
			# Build options with runtime translations (after setting language)
			options = [{"option": _(o["text"]), "option_value": o["value"], "action_type": "callback"} for o in ABSENCE_POLL_OPTIONS]

			# Impersonate bot and DM user
			frappe.set_user(bot_user)
			channel_result = create_direct_message_channel(beneficiary_user)
			channel_id = channel_result if isinstance(channel_result, str) else channel_result.name

			poll_id = create_interactive_poll(
				channel_id=channel_id,
				question=question,
				options=options,
				callback_handler="connectiam.api.beneficiary_absence_workflow.handle_absence_poll_response",
				callback_params={"beneficiary_activity_id": ba.name},
			)

			# Persist poll meta
			frappe.db.set_value("Beneficiary_Activity", ba.name, {
				"absence_poll_id": poll_id,
				"absence_poll_sent_at": now_datetime(),
			})
			frappe.db.commit()
		finally:
			frappe.set_user(current_user)
			frappe.local.lang = current_lang
	except Exception as e:
		frappe.log_error(f"Error sending absence poll for {ba.name}: {str(e)}", "Absence Poll Error")


def handle_absence_poll_response(poll_id, option_id, option_value, option_text, user_id, message_id, **kwargs):
	"""Callback when beneficiary answers the absence poll.

	- Save the chosen value into absence_reason
	- Notify all referents in the beneficiary's communities about the absence
	"""
	try:
		beneficiary_activity_id = kwargs.get("beneficiary_activity_id")
		if not beneficiary_activity_id or not frappe.db.exists("Beneficiary_Activity", beneficiary_activity_id):
			return
		ba = frappe.get_doc("Beneficiary_Activity", beneficiary_activity_id)

		# Save answer to absence_reason
		ba.absence_reason = option_value or option_text
		ba.save(ignore_permissions=True)
		frappe.db.commit()

		# Notify referents
		_notify_referents_of_absence(ba)
		frappe.db.set_value("Beneficiary_Activity", ba.name, "absence_notified_referents_at", now_datetime())
		frappe.db.commit()
	except Exception as e:
		frappe.log_error(f"Error handling absence poll response for {kwargs}: {str(e)}", "Absence Poll Callback Error")


def _notify_referents_of_absence(ba) -> None:
	"""Send a Raven DM to all referents of communities this beneficiary belongs to."""
	try:
		beneficiary = frappe.get_doc("Beneficiary", ba.beneficiary)
		# Find all communities containing this beneficiary
		rows = frappe.get_all(
			"Child Beneficiary - Community",
			filters={"beneficiary": beneficiary.name, "parenttype": "Community"},
			fields=["parent"],
		)
		community_names = [r["parent"] for r in rows] if rows else []
		if not community_names:
			return
		# Fetch referent users for these communities
		referent_rows = frappe.get_all(
			"Child Referent - Community",
			filters={"parent": ["in", community_names]},
			fields=["user", "parent"],
		)
		referent_users = [r["user"] for r in referent_rows if r.get("user")]
		if not referent_users:
			return

		bot_user = frappe.db.get_single_value("Connectiam Global Settings", "bot_user")
		if not bot_user:
			return

		from raven.api.raven_channel import create_direct_message_channel
		from raven.api.raven_message import send_message

		current_user = frappe.session.user
		current_lang = frappe.local.lang
		try:
			for user_id in referent_users:
				try:
					# Impersonate bot and send in the referent's language
					frappe.set_user(bot_user)
					target_lang = frappe.get_cached_value("User", user_id, "language")
					if target_lang:
						frappe.local.lang = target_lang
					channel_result = create_direct_message_channel(user_id)
					channel_id = channel_result if isinstance(channel_result, str) else channel_result.name
					reason_text = _(ba.absence_reason) or _("No reason provided")
					beneficiary_name = getattr(beneficiary, "nickname", None) or beneficiary.name
					# Build message in parts for reliable translations
					h1 = _("⚠️ Absence detected")
					l1 = _("Beneficiary") + f": {beneficiary_name}"
					l2 = _("Activity") + f": {ba.activity}"
					l3 = _("Reason") + f": {reason_text}"
					msg = f"{h1}\n{l1}\n{l2}\n{l3}"
					send_message(channel_id=channel_id, text=msg)
				except Exception:
					pass
		finally:
			frappe.set_user(current_user)
			frappe.local.lang = current_lang
	except Exception as e:
		frappe.log_error(f"Error notifying referents about absence in {ba.name}: {str(e)}", "Absence Referent Notify Error")


def scheduled_absence_workflow_tick():
	"""Run every 5 minutes:
	- If attendance_status is Absent for > 10 minutes and no poll sent -> send poll
	- If poll answered (absence_reason set) and referents not notified -> notify
	- If poll not answered for >= 1 day -> notify referents without a reason
	"""
	now_dt = now_datetime()
	# 1) Send polls
	to_poll = frappe.get_all(
		"Beneficiary_Activity",
		filters={
			"attendance_status": "Absent",
			"absence_poll_id": ["is", "not set"],
		},
		fields=["name", "beneficiary", "activity", "attendance_marked_at", "absence_poll_id"],
	)
	for row in to_poll:
		absence_poll_id = row.get("absence_poll_id")
		if absence_poll_id:
			continue
		marked_at = row.get("attendance_marked_at")
		if not marked_at:
			continue
		# Wait 10 minutes to avoid mistakes toggling status
		if (now_dt - marked_at).total_seconds() >= 3600: #1h
			ba = frappe.get_doc("Beneficiary_Activity", row["name"])
			_send_absence_poll(ba)

	# 2) If answered (absence_reason set) -> ensure referents notified
	#    Also actively check poll votes and set absence_reason if present
	to_check = frappe.get_all(
		"Beneficiary_Activity",
		filters={
			"attendance_status": "Absent",
			"absence_reason": ["is", "not set"],
			"absence_poll_id": ["is", "set"],
		},
		fields=["name", "beneficiary", "absence_poll_id"],
	)
	for row in to_check:
		try:
			beneficiary_user = _get_beneficiary_user(row.get("beneficiary"))
			if not beneficiary_user:
				continue
			# Find any vote for this poll by the beneficiary
			votes = frappe.get_all(
				"Raven Poll Vote",
				filters={"poll_id": row.get("absence_poll_id"), "user_id": beneficiary_user},
				fields=["option"],
			)
			if not votes:
				continue
			# Map option -> option_value
			option_name = votes[0]["option"]
			option_value = None
			try:
				option_value = frappe.db.get_value("Raven Poll Option", option_name, "option_value")
			except Exception:
				option_value = None
			if option_value:
				frappe.db.set_value("Beneficiary_Activity", row["name"], "absence_reason", option_value)
				frappe.db.commit()
		except Exception:
			pass

	# Re-query answered after possibly setting from votes
	answered = frappe.get_all(
		"Beneficiary_Activity",
		filters={
			"attendance_status": "Absent",
			"absence_reason": ["is", "set"],
			"absence_notified_referents_at": ["is", "not set"],
		},
		fields=["name", "beneficiary", "activity"],
	)
	for row in answered:
		ba = frappe.get_doc("Beneficiary_Activity", row["name"])
		_notify_referents_of_absence(ba)
		frappe.db.set_value("Beneficiary_Activity", ba.name, "absence_notified_referents_at", now_dt)
		frappe.db.commit()

	# 3) If not answered for >= 1 day after poll sent -> notify referents without a reason
	unanswered = frappe.get_all(
		"Beneficiary_Activity",
		filters={
			"attendance_status": "Absent",
			"absence_reason": ["is", "not set"],
			"absence_poll_sent_at": ["is", "set"],
			"absence_day_notification_sent_at": ["is", "not set"],
		},
		fields=["name", "beneficiary", "activity", "absence_poll_sent_at"],
	)
	for row in unanswered:
		poll_sent_at = row.get("absence_poll_sent_at")
		if not poll_sent_at:
			continue
		if now_dt >= add_to_date(poll_sent_at, days=1):
			# Notify referents with no reason
			ba = frappe.get_doc("Beneficiary_Activity", row["name"])
			try:
				beneficiary = frappe.get_doc("Beneficiary", ba.beneficiary)
				rows = frappe.get_all(
					"Child Beneficiary - Community",
					filters={"beneficiary": beneficiary.name, "parenttype": "Community"},
					fields=["parent"],
				)
				community_names = [r["parent"] for r in rows] if rows else []
				referent_rows = frappe.get_all(
					"Child Referent - Community",
					filters={"parent": ["in", community_names]},
					fields=["user"],
				)
				referent_users = [r["user"] for r in referent_rows if r.get("user")]
				bot_user = frappe.db.get_single_value("Connectiam Global Settings", "bot_user")
				if bot_user and referent_users:
					from raven.api.raven_channel import create_direct_message_channel
					from raven.api.raven_message import send_message
					current_user = frappe.session.user
					current_lang = frappe.local.lang
					for user_id in referent_users:
						try:
							frappe.set_user(bot_user)
							target_lang = frappe.get_cached_value("User", user_id, "language")
							if target_lang:
								frappe.local.lang = target_lang
							channel_result = create_direct_message_channel(user_id)
							channel_id = channel_result if isinstance(channel_result, str) else channel_result.name
							beneficiary_name = getattr(beneficiary, "nickname", None) or beneficiary.name
							# Build message in parts for reliable translations
							h1 = _("⚠️ Absence pending")
							l1 = _("Beneficiary") + f": {beneficiary_name}"
							l2 = _("Activity") + f": {ba.activity}"
							l3 = _("Reason") + f": " + _("No response from beneficiary")
							msg = f"{h1}\n{l1}\n{l2}\n{l3}"
							send_message(channel_id=channel_id, text=msg)
						except Exception:
							pass
						finally:
							frappe.set_user(current_user)
							frappe.local.lang = current_lang
				frappe.db.set_value("Beneficiary_Activity", ba.name, "absence_day_notification_sent_at", now_dt)
				frappe.db.commit()
			except Exception as e:
				frappe.log_error(f"Error sending 1-day absence notification for {ba.name}: {str(e)}", "Absence Day Notify Error")


