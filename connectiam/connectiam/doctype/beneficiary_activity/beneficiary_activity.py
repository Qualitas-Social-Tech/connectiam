# Copyright (c) 2024, QualitasSocialTech and contributors
# For license information, please see license.txt

import json
import frappe
from frappe.model.document import Document
from frappe.utils import now
from frappe import _
import requests
import random

class Beneficiary_Activity(Document):
	def before_insert(self):
		# Get the logged in user
		logged_user = frappe.session.user

		# Set 'recommended_by_user' to the current user if available
		if logged_user and logged_user != "Guest":
			self.recommended_by_user = logged_user
		else:
			self.recommended_by_user = ""
		
		# Look up the workspace for this user
		workspace_member = frappe.get_all(
			"Connectiam Workspace Member",
			filters={"user": logged_user},
			fields=["workspace"]
		)
		
		# Check if user belongs to a workspace
		if not workspace_member:
			frappe.throw(_("You don't belong to any workspace. Cannot create this document."))
		
		# Set the workspace field
		self.workspace = workspace_member[0].workspace
		
	def validate(self):
		if self.is_new():
			already_participates = frappe.db.exists({
				'doctype': 'Beneficiary_Activity',
				'activity': self.activity,
				'beneficiary': self.beneficiary
			})

			if already_participates:
				frappe.throw(_("This beneficiary is already assigned in this activity"))

		if self.status in ('Accepted', 'Prescribed', 'Joined'):
			self.validate_capacity()

	def validate_capacity(self):
		# Get activity details
		if not frappe.db.exists("Activity", self.activity):
			frappe.throw(_("Activity does not exist"))

		activity_doc = frappe.get_doc("Activity", self.activity)
	
		# Check if activity has limited places
		if activity_doc.limited_places and activity_doc.capacity:
			# Get count of accepted participants
			participant_count = frappe.db.count('Beneficiary_Activity',
				filters={
					'activity': self.activity,
					"status": ["in", ["Joined", "Accepted", "Prescribed"]]
				})
			
			if int(participant_count) >= int(activity_doc.capacity):
				frappe.throw(_("This activity has reached its maximum capacity"))
        
			
	def before_save(self):
		if self.status == "Recommended":
			self.send_recommendation_through_raven()
			self.recommendation_date = now()
			self.remove_beneficiary_from_raven_group()
		elif self.status == "Accepted":
			added = self.add_beneficiary_to_raven_group()
			self.acceptance_date = now()
			if added:
				self.announce_beneficiary_joined_in_raven_channel()
		elif self.status == "Joined":
			added = self.add_beneficiary_to_raven_group()
			self.acceptance_date = now()
			if added:
				self.announce_beneficiary_joined_in_raven_channel()
		elif self.status == "Rejected":
			self.rejection_date = now()
			self.remove_beneficiary_from_raven_group()
			print(self.rejection_date)
		elif self.status == "Unregistered":
			# Notify only when transitioning from a previously engaged state
			prev_status = None
			if not self.is_new():
				prev_status = frappe.db.get_value("Beneficiary_Activity", self.name, "status")
			self.unregistration_date = now()
			self.remove_beneficiary_from_raven_group()
			if prev_status in ("Accepted", "Joined", "Prescribed"):
				self.send_unregistration_through_raven()
		elif self.status == "Prescribed":
			# Only send on transition into Prescribed to avoid duplicate notifications
			prev_status = None
			if not self.is_new():
				prev_status = frappe.db.get_value("Beneficiary_Activity", self.name, "status")
			if self.is_new() or prev_status != "Prescribed":
				self.acceptance_date = now()
				# send a message to the beneficiary through raven
				self.send_prescription_through_raven()
				added = self.add_beneficiary_to_raven_group()
				if added:
					self.announce_beneficiary_joined_in_raven_channel()
				
		# Track attendance_status changes to drive absence workflow
		try:
			prev_attendance = None
			if not self.is_new():
				prev_attendance = frappe.db.get_value("Beneficiary_Activity", self.name, "attendance_status")
			if self.is_new() or prev_attendance != self.attendance_status:
				self.attendance_marked_at = now()
				# If toggled away from Absent, clear absence workflow tracking
				if self.attendance_status != "Absent":
					self.absence_poll_id = None
					self.absence_poll_sent_at = None
					self.absence_notified_referents_at = None
					self.absence_day_notification_sent_at = None
		except Exception:
			pass
			
	def add_beneficiary_to_raven_group(self):
		# Get the activity and its Raven channel
		activity_doc = frappe.get_doc("Activity", self.activity)
		if not activity_doc.raven_channel:
			return False
		
		# Get the beneficiary and their user
		beneficiary_doc = frappe.get_doc("Beneficiary", self.beneficiary)
		if not beneficiary_doc.frappe_user:
			return False
			
		# Check if the beneficiary is already a member
		existing_member = frappe.db.get_value("Raven Channel Member", 
			{"channel_id": activity_doc.raven_channel, "user_id": beneficiary_doc.frappe_user}, 
			"name")
		
		if not existing_member:
			# Create a membership for the beneficiary (non-admin)
			raven_member = frappe.get_doc({
				"doctype": "Raven Channel Member",
				"channel_id": activity_doc.raven_channel,
				"user_id": beneficiary_doc.frappe_user,
				"is_admin": False
			})
			raven_member.insert(ignore_permissions=True)
			return True
		
		return False

	def remove_beneficiary_from_raven_group(self):
		# Get the activity and its Raven channel
		activity_doc = frappe.get_doc("Activity", self.activity)
		if not activity_doc.raven_channel:
			return
		
		# Get the beneficiary and their user
		beneficiary_doc = frappe.get_doc("Beneficiary", self.beneficiary)
		if not beneficiary_doc.frappe_user:
			return
		
		# Find and remove the membership if present
		member_name = frappe.db.get_value(
			"Raven Channel Member",
			{"channel_id": activity_doc.raven_channel, "user_id": beneficiary_doc.frappe_user},
			"name"
		)
		if member_name:
			try:
				frappe.delete_doc("Raven Channel Member", member_name, ignore_permissions=True)
			except Exception:
				# Non-blocking: if deletion fails, continue saving the document
				pass

	def announce_beneficiary_joined_in_raven_channel(self):
		# Post a welcome message in the activity Raven channel using the bot user
		activity_doc = frappe.get_doc("Activity", self.activity)
		if not activity_doc.raven_channel:
			return
		
		beneficiary_doc = frappe.get_doc("Beneficiary", self.beneficiary)
		if not beneficiary_doc.frappe_user:
			return
		
		# Resolve a human-friendly display name
		display_name = frappe.get_value("User", beneficiary_doc.frappe_user, "full_name")
		if not display_name:
			display_name = frappe.get_value("User", beneficiary_doc.frappe_user, "first_name") or beneficiary_doc.frappe_user
		
		messages = [
			"Ei a tothom, [User] s'ha unit a l'activitat! Digueu-li hola i doneu-li la benvinguda!",
			"Benvingut, [User]! Ens alegra que t'hagis unit.",
			"[User] ja és aquí! Donem-li una càlida benvinguda.",
			"[User] s'ha unit—no dubteu a saludar!",
			"Ens fa il·lusió que t'hi hagis sumat, [User]! Tothom, donem-li la benvinguda!",
		]
		text = random.choice(messages).replace("[User]", display_name)
		
		bot_user = frappe.db.get_single_value("Connectiam Global Settings", "bot_user")
		if not bot_user:
			frappe.log_error("No bot_user configured in Connectiam Global Settings", "Raven Welcome Message Error")
			return
		
		current_user = frappe.session.user
		try:
			frappe.set_user(bot_user)
			from raven.api.raven_message import send_message
			send_message(channel_id=activity_doc.raven_channel, text=text)
		except Exception as e:
			frappe.log_error(f"Failed to send welcome message in channel {activity_doc.raven_channel}: {str(e)}", "Raven Welcome Message Error")
		finally:
			frappe.set_user(current_user)

	@frappe.whitelist()
	def send_unregistration_through_raven(self):
		"""
		Notify the beneficiary that they have been unregistered from the activity
		and inform them they may contact their referent for any inquiry.
		"""

		# Validate required docs
		if not frappe.db.exists("Activity", self.activity):
			return
		activity_doc = frappe.get_doc("Activity", self.activity)

		if not frappe.db.exists("Beneficiary", self.beneficiary):
			return
		beneficiary_doc = frappe.get_doc("Beneficiary", self.beneficiary)
		if not beneficiary_doc.frappe_user:
			frappe.log_error(f"Beneficiary {self.beneficiary} has no Frappe user account", "Raven Unregistration")
			return

		try:
			# Get the bot user
			bot_user = frappe.db.get_single_value("Connectiam Global Settings", "bot_user")
			if not bot_user:
				frappe.log_error("No bot_user configured in Connectiam Global Settings", "Raven Unregistration Error")
				return

			# Store current user and language, then switch to beneficiary's language
			current_user = frappe.session.user
			current_lang = frappe.local.lang
			beneficiary_lang = frappe.get_cached_value("User", beneficiary_doc.frappe_user, "language")
			if beneficiary_lang:
				frappe.local.lang = beneficiary_lang

			# Build message
			header = _('You have been unregistered from activity {0}.').format(activity_doc.activity_title)
			footer = _('If you have any questions, you can contact your referent.')
			message = f"ℹ️ {header}\n\n{footer}"

			# Impersonate bot and send DM
			from raven.api.raven_message import send_message
			from raven.api.raven_channel import create_direct_message_channel

			frappe.set_user(bot_user)
			channel_result = create_direct_message_channel(beneficiary_doc.frappe_user)
			channel_id = channel_result if isinstance(channel_result, str) else channel_result.name
			send_message(channel_id=channel_id, text=message)

			# Restore user and language
			frappe.set_user(current_user)
			frappe.local.lang = current_lang

		except Exception as e:
			# Restore context in case of error
			if 'current_user' in locals():
				frappe.set_user(current_user)
			if 'current_lang' in locals():
				frappe.local.lang = current_lang
			frappe.log_error(f"Error sending unregistration notification to beneficiary {self.beneficiary}: {str(e)}", "Raven Unregistration Error")

	@frappe.whitelist()
	def send_recommendation_through_raven(self):
		"""
		When the activity is recommended to the beneficiary,
		send the activity recommendation through Raven with interactive poll
		"""

		# Get the activity details
		if not frappe.db.exists("Activity", self.activity):
			return
		
		activity_doc = frappe.get_doc("Activity", self.activity)

		# Check if beneficiary exists
		if not frappe.db.exists("Beneficiary", self.beneficiary):
			return
		
		beneficiary_doc = frappe.get_doc("Beneficiary", self.beneficiary)
		
		# Check if beneficiary has a Frappe user account for Raven
		if not beneficiary_doc.frappe_user:
			frappe.log_error(f"Beneficiary {self.beneficiary} has no Frappe user account", "Raven Recommendation")
			return
		
		# Format dates from activity
		start_date = activity_doc.activity_start.strftime("%d/%m/%Y") if activity_doc.activity_start else None
		end_date = activity_doc.activity_end.strftime("%d/%m/%Y") if activity_doc.activity_end else None
		start_time = activity_doc.activity_start.strftime("%H:%M") if activity_doc.activity_start else None
		end_time = activity_doc.activity_end.strftime("%H:%M") if activity_doc.activity_end else None
		
		# Get recommender info
		recommended_by_nickname = None
		if self.recommended_by_user:
			if frappe.db.exists("User", self.recommended_by_user):
				recommended_by_nickname = frappe.get_value("User", self.recommended_by_user, "first_name")
		
		try:
			# Get the bot user from Connectiam Global Settings
			bot_user = frappe.db.get_single_value("Connectiam Global Settings", "bot_user")
			if not bot_user:
				frappe.log_error("No bot_user configured in Connectiam Global Settings", "Raven Recommendation Error")
				return
			
			# Store current user and language to restore later
			current_user = frappe.session.user
			current_lang = frappe.local.lang
			
			# Get beneficiary's language preference
			beneficiary_lang = frappe.get_cached_value("User", beneficiary_doc.frappe_user, "language")
			print(f"Beneficiary language: {beneficiary_lang}")
			print(f"Current lang before: {frappe.local.lang}")
			
			if beneficiary_lang:
				frappe.local.lang = beneficiary_lang
				print(f"Current lang after: {frappe.local.lang}")
			
			# Build the question message AFTER setting the language context
			translated_header = _('New Activity Recommendation')
			print(f"Translated header: '{translated_header}' (lang: {frappe.local.lang})")
			question = f"🎯 {translated_header}\n\n"
			question += f"{activity_doc.activity_title}\n\n"
			
			if activity_doc.activity_description:
				question += f"📝 {activity_doc.activity_description}\n\n"
			
			if start_date:
				question += f"📅 {_('Date')}: {start_date}"
				if end_date and end_date != start_date:
					question += f" - {end_date}"
				question += "\n"
			
			if start_time:
				question += f"⏰ {_('Time')}: {start_time}"
				if end_time and end_time != start_time:
					question += f" - {end_time}"
				question += "\n"
			
			if recommended_by_nickname:
				question += f"👤 {_('Recommended by')}: {recommended_by_nickname}\n"
			
			question += f"\n{_('Would you like to participate in this activity?')}"
			
			# Define the response options (also in the beneficiary's language)
			options = [
				{
					"option": f"✅ {_('Yes, I want to participate!')}",
					"option_value": "accept",
					"action_type": "callback"
				},
				{
					"option": f"❌ {_('No, not interested')}",
					"option_value": "reject", 
					"action_type": "callback"
				}
			]
			
			# Send the interactive poll through Raven
			from raven.api.raven_poll import create_interactive_poll
			from raven.api.raven_channel import create_direct_message_channel
			
			# Impersonate the bot user for sending the message
			frappe.set_user(bot_user)
			
			# Create or get DM channel with beneficiary
			channel_result = create_direct_message_channel(beneficiary_doc.frappe_user)
			print(f"Channel result: {channel_result}, type: {type(channel_result)}")
			
			# create_direct_message_channel returns either:
			# - A string (channel name) if channel already exists
			# - A document object if new channel was created
			if isinstance(channel_result, str):
				channel_id = channel_result
			else:
				# It's a document object, get the name
				channel_id = channel_result.name
			
			print(f"Using channel_id: {channel_id}")
			
			# Send interactive poll
			poll_id = create_interactive_poll(
				channel_id=channel_id,
				question=question,
				options=options,
				callback_handler="connectiam.connectiam.doctype.beneficiary_activity.beneficiary_activity.handle_activity_recommendation_response",
				callback_params={
					"beneficiary_activity_id": self.name,
					"activity_id": self.activity,
					"beneficiary_id": self.beneficiary,
					"activity_title": activity_doc.activity_title
				}
			)

			frappe.log_error(f"Successfully sent activity recommendation poll {poll_id} to beneficiary {self.beneficiary}", "Raven Recommendation Success")
	
			# Restore original user and language
			frappe.set_user(current_user)
			frappe.local.lang = current_lang
			
		except Exception as e:
			# Make sure to restore original user and language even if there's an error
			if 'current_user' in locals():
				frappe.set_user(current_user)
			if 'current_lang' in locals():
				frappe.local.lang = current_lang
			print(f"Error sending activity recommendation to beneficiary {self.beneficiary}: {str(e)}")
			frappe.log_error(f"Error sending activity recommendation to beneficiary {self.beneficiary}: {str(e)}", "Raven Recommendation Error")

	@frappe.whitelist()
	def send_prescription_through_raven(self):
		"""
		When the activity is prescribed to the beneficiary,
		send the activity prescription notification through Raven
		"""

		# Get the activity details
		if not frappe.db.exists("Activity", self.activity):
			return
		
		activity_doc = frappe.get_doc("Activity", self.activity)

		# Check if beneficiary exists
		if not frappe.db.exists("Beneficiary", self.beneficiary):
			return
		
		beneficiary_doc = frappe.get_doc("Beneficiary", self.beneficiary)
		
		# Check if beneficiary has a Frappe user account for Raven
		if not beneficiary_doc.frappe_user:
			frappe.log_error(f"Beneficiary {self.beneficiary} has no Frappe user account", "Raven Prescription")
			return
		
		# Format dates from activity
		start_date = activity_doc.activity_start.strftime("%d/%m/%Y") if activity_doc.activity_start else None
		end_date = activity_doc.activity_end.strftime("%d/%m/%Y") if activity_doc.activity_end else None
		start_time = activity_doc.activity_start.strftime("%H:%M") if activity_doc.activity_start else None
		end_time = activity_doc.activity_end.strftime("%H:%M") if activity_doc.activity_end else None
		
		try:
			# Get the bot user from Connectiam Global Settings
			bot_user = frappe.db.get_single_value("Connectiam Global Settings", "bot_user")
			if not bot_user:
				frappe.log_error("No bot_user configured in Connectiam Global Settings", "Raven Prescription Error")
				return
			
			# Store current user and language to restore later
			current_user = frappe.session.user
			current_lang = frappe.local.lang
			
			# Get beneficiary's language preference
			beneficiary_lang = frappe.get_cached_value("User", beneficiary_doc.frappe_user, "language")
			print(f"Beneficiary language: {beneficiary_lang}")
			print(f"Current lang before: {frappe.local.lang}")
			
			if beneficiary_lang:
				frappe.local.lang = beneficiary_lang
				print(f"Current lang after: {frappe.local.lang}")
			
			# Build the prescription message AFTER setting the language context
			translated_header = _('Activity Prescribed')
			print(f"Translated header: '{translated_header}' (lang: {frappe.local.lang})")
			message = f"📋 <b>{translated_header}</b><br><br>"
			message += f"✅ {_('You have been enrolled in the following activity')}:<br><br>"
			message += f"<b>{activity_doc.activity_title}</b><br><br>"
			
			if activity_doc.activity_description:
				message += f"📝 <b>{_('Description')}:</b><br>{activity_doc.activity_description}<br><br>"
			
			if start_date:
				message += f"📅 <b>{_('Date')}:</b> {start_date}"
				if end_date and end_date != start_date:
					message += f" - {end_date}"
				message += "<br><br>"
			
			if start_time:
				message += f"⏰ <b>{_('Time')}:</b> {start_time}"
				if end_time and end_time != start_time:
					message += f" - {end_time}"
				message += "<br><br>"
			
			message += f"🎯 <b>{_('Important')}:</b> {_('This activity has been specifically prescribed for you. Please make sure to attend!')}"
			
			# Send the message through Raven
			from raven.api.raven_message import send_message
			from raven.api.raven_channel import create_direct_message_channel
			
			# Impersonate the bot user for sending the message
			frappe.set_user(bot_user)
			
			# Create or get DM channel with beneficiary
			channel_result = create_direct_message_channel(beneficiary_doc.frappe_user)
			print(f"Channel result: {channel_result}, type: {type(channel_result)}")
			
			# create_direct_message_channel returns either:
			# - A string (channel name) if channel already exists
			# - A document object if new channel was created
			if isinstance(channel_result, str):
				channel_id = channel_result
			else:
				# It's a document object, get the name
				channel_id = channel_result.name
			
			print(f"Using channel_id: {channel_id}")
			
			# Send message
			send_message(
				channel_id=channel_id,
				text=message
			)

			frappe.log_error(f"Successfully sent activity prescription notification to beneficiary {self.beneficiary}", "Raven Prescription Success")
	
			# Restore original user and language
			frappe.set_user(current_user)
			frappe.local.lang = current_lang
			
		except Exception as e:
			# Make sure to restore original user and language even if there's an error
			if 'current_user' in locals():
				frappe.set_user(current_user)
			if 'current_lang' in locals():
				frappe.local.lang = current_lang
			print(f"Error sending activity prescription to beneficiary {self.beneficiary}: {str(e)}")
			frappe.log_error(f"Error sending activity prescription to beneficiary {self.beneficiary}: {str(e)}", "Raven Prescription Error")


def notify_recommender_about_rejection(beneficiary_activity) -> bool:
	"""
	Notify the user who recommended the activity (or the document owner as fallback)
	that the beneficiary rejected the recommendation, using Raven DM as the bot user.
	Returns True if a notification attempt was made successfully, False otherwise.
	"""
	current_user = frappe.session.user
	current_lang = frappe.local.lang
	try:
		# Prefer the explicit recommender; if empty, fall back to the document owner
		recommended_user = getattr(beneficiary_activity, "recommended_by_user", None) or getattr(beneficiary_activity, "owner", None)
		if not recommended_user:
			return False

		# Resolve bot user
		bot_user = frappe.db.get_single_value("Connectiam Global Settings", "bot_user")
		if not bot_user:
			return False

		# Switch to recommender's language for message translation
		recommender_lang = frappe.get_cached_value("User", recommended_user, "language")
		if recommender_lang:
			frappe.local.lang = recommender_lang

		# Prepare placeholders
		beneficiary_nickname = None
		if getattr(beneficiary_activity, "beneficiary", None) and frappe.db.exists("Beneficiary", beneficiary_activity.beneficiary):
			beneficiary_nickname = frappe.get_value("Beneficiary", beneficiary_activity.beneficiary, "nickname")
		activity_title = None
		if getattr(beneficiary_activity, "activity", None) and frappe.db.exists("Activity", beneficiary_activity.activity):
			activity_title = frappe.get_value("Activity", beneficiary_activity.activity, "activity_title")

		b_label = beneficiary_nickname or getattr(beneficiary_activity, "beneficiary", None)
		a_label = activity_title or getattr(beneficiary_activity, "activity", None)

		# Localized text
		text = _("The beneficiary {0} rejected your activity recommendation for the activity {1}").format(b_label, a_label)
		text = "❌ " + text
		# Send DM via Raven as bot
		from raven.api.raven_message import send_message
		from raven.api.raven_channel import create_direct_message_channel

		frappe.set_user(bot_user)
		channel_result = create_direct_message_channel(recommended_user)
		channel_id = channel_result if isinstance(channel_result, str) else channel_result.name
		send_message(channel_id=channel_id, text=text)
		return True
	except Exception as e:
		frappe.log_error(f"Error notifying recommender about rejection: {str(e)}", "Activity Recommendation Rejection Notify Error")
		return False
	finally:
		try:
			frappe.set_user(current_user)
			frappe.local.lang = current_lang
		except Exception:
			pass



def send_activity_full_notification_to_beneficiary(user_id, activity_title, poll_id) -> None:
	"""
	Send a localized bot reply informing the beneficiary that the activity is full
	and they cannot join, advising to contact their referent for further inquiries.
	"""
	current_user = frappe.session.user
	current_lang = frappe.local.lang
	try:
		bot_user = frappe.db.get_single_value("Connectiam Global Settings", "bot_user")
		if not bot_user:
			frappe.log_error("No bot_user configured for sending activity full message", "Activity Full Notify Error")
			return

		# Switch to beneficiary's language for message translation
		beneficiary_lang = frappe.get_cached_value("User", user_id, "language")
		if beneficiary_lang:
			frappe.local.lang = beneficiary_lang

		# Prepare the message text (piecewise for better translations)
		header = _("The activity") + f" {activity_title} " + _("is full and you cannot join.")
		footer = _("If you have any questions, please contact your referent.")
		text = f"❌ {header}\n\n{footer}"

		# Send DM via Raven as bot
		from raven.api.raven_message import send_message
		from raven.api.raven_channel import create_direct_message_channel

		frappe.set_user(bot_user)
		channel_result = create_direct_message_channel(user_id)
		channel_id = channel_result if isinstance(channel_result, str) else channel_result.name
		send_message(channel_id=channel_id, text=text)
	except Exception as e:
		frappe.log_error(f"Error sending activity full notification to user {user_id}: {str(e)}", "Activity Full Notify Error")
	finally:
		try:
			frappe.set_user(current_user)
			frappe.local.lang = current_lang
		except Exception:
			pass


def handle_activity_recommendation_response(poll_id, option_id, option_value, option_text, user_id, message_id, **kwargs):
	"""
	Handle the beneficiary's response to an activity recommendation poll
	"""
	try:
		beneficiary_activity_id = kwargs.get("beneficiary_activity_id")
		activity_title = kwargs.get("activity_title", "the activity")
		
		if not beneficiary_activity_id:
			frappe.log_error("Missing beneficiary_activity_id in poll callback", "Activity Recommendation Response Error")
			return
		
		# Get the beneficiary activity document
		if not frappe.db.exists("Beneficiary_Activity", beneficiary_activity_id):
			frappe.log_error(f"Beneficiary_Activity {beneficiary_activity_id} not found", "Activity Recommendation Response Error")
			return
		
		beneficiary_activity = frappe.get_doc("Beneficiary_Activity", beneficiary_activity_id)
		
		# Get beneficiary's language preference for confirmation messages
		beneficiary_lang = frappe.get_cached_value("User", user_id, "language")
		current_lang = frappe.local.lang
		if beneficiary_lang:
			frappe.local.lang = beneficiary_lang
		
		# Update status based on response
		if option_value == "accept":
			beneficiary_activity.status = "Accepted"
			beneficiary_activity.acceptance_date = now()
			# Attempt to save. If capacity is full, this will raise and we handle by notifying the user.
			try:
				beneficiary_activity.save(ignore_permissions=True)
				frappe.db.commit()
			except Exception:
				# Activity is likely full. Notify the beneficiary and do not send the normal confirmation.
				send_activity_full_notification_to_beneficiary(user_id, activity_title, poll_id)
				# Restore original language and stop further processing.
				frappe.local.lang = current_lang
				return
			# Saved successfully, prepare the normal confirmation message.
			confirmation_message = f'✅ {_("Great! You have been enrolled in {0}. You will receive more details soon!").format(activity_title)}'
			
		elif option_value == "reject":
			beneficiary_activity.status = "Rejected"
			beneficiary_activity.rejection_date = now()
			beneficiary_activity.save(ignore_permissions=True)
			frappe.db.commit()
			# Notify the recommender about the rejection
			notify_recommender_about_rejection(beneficiary_activity)
			# Do not send any confirmation message to the beneficiary on rejection
			confirmation_message = None
		
		else:
			frappe.log_error(f"Unknown option_value: {option_value}", "Activity Recommendation Response Error")
			return
		
		# Send confirmation message back to the beneficiary (as bot user) only when applicable
		if confirmation_message:
			bot_user = frappe.db.get_single_value("Connectiam Global Settings", "bot_user")
			if bot_user:
				# Store current user to restore later
				current_user = frappe.session.user
				
				# Send DM via Raven as bot
				from raven.api.raven_message import send_message
				from raven.api.raven_channel import create_direct_message_channel
				
				frappe.set_user(bot_user)
				channel_result = create_direct_message_channel(user_id)
				channel_id = channel_result if isinstance(channel_result, str) else channel_result.name
				send_message(channel_id=channel_id, text=confirmation_message)
				
				# Restore original user
				frappe.set_user(current_user)
			else:
				print("No bot_user configured for sending confirmation message")
				frappe.log_error("No bot_user configured for sending confirmation message", "Activity Recommendation Response Error")
		
		# Log the successful response
		frappe.log_error(
			f"Beneficiary {user_id} responded '{option_value}' to activity recommendation {beneficiary_activity_id}",
			"Activity Recommendation Response Success"
		)
		
		# Restore original language
		frappe.local.lang = current_lang
		
	except Exception as e:
		# Restore original language even on error
		if 'current_lang' in locals():
			frappe.local.lang = current_lang
		print(f"Error handling activity recommendation response: {str(e)}")
		frappe.log_error(f"Error handling activity recommendation response: {str(e)}", "Activity Recommendation Response Error")


@frappe.whitelist()
def recommend_activity_to_beneficiary(data):
	data = json.loads(data)
	activity = data.get('activity')
	beneficiary = data.get('beneficiary')
	
	# Enforce capacity for limited activities: if full, fail recommendation
	if not activity or not beneficiary:
		return {"error": _("Missing required parameters")}

	if not frappe.db.exists("Activity", activity):
		return {"error": _("Activity not found")}

	activity_doc = frappe.get_doc("Activity", activity)
	if activity_doc.limited_places and activity_doc.capacity:
		participant_count = frappe.db.count(
			'Beneficiary_Activity',
			filters={
				'activity': activity,
				"status": ["in", ["Joined", "Accepted", "Prescribed"]]
			}
		)
		if int(participant_count) >= int(activity_doc.capacity):
			return {"error": _("This activity has reached its maximum capacity")}

	# Check if a record already exists for this beneficiary and activity
	existing = frappe.get_list('Beneficiary_Activity',
		filters={
			'activity': activity,
			'beneficiary': beneficiary,
			'docstatus': ['!=', 2]  # Not cancelled
		},
		fields=['name']
	)

	try:
		if existing:
			# Update existing record
			doc = frappe.get_doc('Beneficiary_Activity', existing[0].name)
			doc.status = "Recommended"
			doc.recommendation_date = now()
			doc.save()
		else:
			# Create new record
			doc = frappe.get_doc({
				"doctype": "Beneficiary_Activity",
				"activity": activity,
				"beneficiary": beneficiary,
				"status": "Recommended",
				"recommendation_date": now()
			})
			doc.insert()
		return {"success": True}
	except Exception as e:
		return {"error": str(e)}


@frappe.whitelist()
def unregister_beneficiary_from_activity(data):
	try:
		data = json.loads(data)
		activity = data.get('activity')
		beneficiary = data.get('beneficiary')

		if not activity or not beneficiary:
			return {'error': _('Missing required parameters')}

		existing = frappe.get_list('Beneficiary_Activity',
			filters={
				'activity': activity,
				'beneficiary': beneficiary,
				'docstatus': ['!=', 2]  # Not cancelled
			},
			fields=['name']
		)

		if not existing:
			return {'error': _('No assigned recommendation found for this beneficiary and activity')}

		# Update the beneficiary_activity record instead of deleting
		doc = frappe.get_doc('Beneficiary_Activity', existing[0].name)
		doc.status = "Unregistered"
		doc.unregistration_date = now()
		doc.save()
		frappe.db.commit()

		return {'message': _('Successfully unregistered beneficiary from activity')}

	except Exception as e:
		frappe.log_error(f"Error in unregister_beneficiary_from_activity: {str(e)}")
		return {'error': _('An error occurred while unregistering the beneficiary')}


@frappe.whitelist()
def prescribe_activity_to_beneficiary(data):
	try:
		data = json.loads(data)
		activity = data.get('activity')
		beneficiary = data.get('beneficiary')

		if not activity or not beneficiary:
			return {"error": _("Missing required parameters")}

		# Enforce capacity for limited activities
		if not frappe.db.exists("Activity", activity):
			return {"error": _("Activity not found")}

		activity_doc = frappe.get_doc("Activity", activity)
		if activity_doc.limited_places and activity_doc.capacity:
			participant_count = frappe.db.count(
				'Beneficiary_Activity',
				filters={
					'activity': activity,
					'status': ["in", ["Joined", "Accepted", "Prescribed"]]
				}
			)
			if int(participant_count) >= int(activity_doc.capacity):
				return {"error": _("This activity has reached its maximum capacity")}

		# Check if a record already exists for this beneficiary and activity
		existing = frappe.get_list('Beneficiary_Activity',
			filters={
				'activity': activity,
				'beneficiary': beneficiary,
				'docstatus': ['!=', 2]
			},
			fields=['name']
		)

		if existing:
			# Update existing record
			doc = frappe.get_doc('Beneficiary_Activity', existing[0].name)
			doc.status = 'Prescribed'
			doc.acceptance_date = now()
			doc.save()
		else:
			# Create new record
			doc = frappe.get_doc({
				"doctype": "Beneficiary_Activity",
				"activity": activity,
				"beneficiary": beneficiary,
				"status": "Prescribed",
				"acceptance_date": now()
			})
			doc.insert()

		return {"success": True}
	except Exception as e:
		frappe.log_error(f"Error in prescribe_activity_to_beneficiary: {str(e)}")
		return {"error": _("An error occurred while prescribing the activity")}
