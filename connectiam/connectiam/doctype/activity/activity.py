# Copyright (c) 2024, QualitasSocialTech and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document
from frappe import _
from connectiam.permissions import get_user_workspace

class Activity(Document):
	def before_insert(self):
		# Get the logged in user
		logged_user = frappe.session.user
		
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
	
	def after_insert(self):
		# needed to be after insert so that this document already exists
		self.create_activity_raven_group()
	
	def before_save(self):
		if not self.is_new() and self.has_value_changed("organized_by_user"):
			self.change_organizer_in_raven_group()

	def on_trash(self):
		# Delete the associated Raven channel when the Activity is deleted
		if self.raven_channel:
			try:
				# Store the channel name in a variable
				channel_name = self.raven_channel
				
				# Set raven_channel to None to avoid reference issues during deletion
				self.raven_channel = None
				self.db_set('raven_channel', None, update_modified=False)
				
				# Delete the Raven channel
				frappe.delete_doc("Raven Channel", channel_name, ignore_permissions=True)
				frappe.db.commit()
			except Exception as e:
				frappe.log_error(f"Failed to delete Raven channel {channel_name} for Activity {self.name}: {str(e)}")

	def add_volunteer_to_telegram_group(self):
		pass #TODO: Implement this

	@frappe.whitelist()
	def get_assigned_beneficiaries(self):
		filters = {
			"activity": self.name,
			"status": ["in", ["Recommended", "Accepted", "Joined", "Prescribed"]]
		}
		beneficiary_activity_list = frappe.get_list(
			"Beneficiary_Activity", filters=filters, fields=["*"]
		)

	 
		assigned_beneficiaries_list = []
		for item in beneficiary_activity_list:
			beneficiary_doc = frappe.get_doc("Beneficiary", item.beneficiary)
			assigned_beneficiaries_list.append(
				{
					"nickname": beneficiary_doc.nickname,
					"beneficiary": beneficiary_doc.name,
					"status": item.status,
					"attendance_status": item.attendance_status,
					"absence_reason": item.absence_reason,
				}
			)

		return {
			"assigned_beneficiaries_list": assigned_beneficiaries_list,
		}

	@frappe.whitelist()
	def get_suggested_beneficiaries(self):
		# Prefer the activity's workspace; fallback to the current user's workspace
		workspace = self.workspace or frappe.db.get_value("Activity", self.name, "workspace") or get_user_workspace(frappe.session.user)
		if not workspace:
			return {"suggested_beneficiaries_list": []}
		activity_interests_query = f"""
		SELECT DISTINCT interest.item
		FROM `tabActivity` activity
		INNER JOIN `tabChild Hobby` child_interests ON
				child_interests.parent = activity.name
		INNER JOIN `tabHobby` interest ON
				child_interests.hobby = interest.name
		WHERE
			activity.name = %s;
		"""
		activity_interests_result = frappe.db.sql(activity_interests_query, (self.name,), as_list=1)

		# If the activity has no hobbies, don't suggest beneficiaries
		if not activity_interests_result:
			return {"suggested_beneficiaries_list": []}

		suggested_beneficiaries_query = f"""
				SELECT beneficiary.*, GROUP_CONCAT(interest.item SEPARATOR ', ') as matched_hobbies
					FROM tabBeneficiary beneficiary 
					INNER JOIN `tabChild Hobby` child_interests ON
							child_interests.parent = beneficiary.name
					INNER JOIN `tabHobby` interest ON
							child_interests.hobby = interest.name
					WHERE
						(
							beneficiary.name NOT IN (
								SELECT beneficiary_activity.beneficiary 
								FROM `tabBeneficiary_Activity` beneficiary_activity
								WHERE beneficiary_activity.activity = %s
							)
							OR
							beneficiary.name IN (
								SELECT beneficiary_activity.beneficiary 
								FROM `tabBeneficiary_Activity` beneficiary_activity
								WHERE beneficiary_activity.activity = %s
								AND beneficiary_activity.status IN ('Unregistered', 'Rejected')
							)
						)
		"""
		# Filter beneficiaries by the relevant workspace
		suggested_beneficiaries_query += f" AND beneficiary.workspace = {frappe.db.escape(workspace)}"
		if activity_interests_result:
			suggested_beneficiaries_query += "AND ("
			suggested_beneficiaries_query += " OR ".join(
				f"interest.item = '{interest[0]}'" for interest in activity_interests_result
			)
			suggested_beneficiaries_query += ") "

		suggested_beneficiaries_query += "GROUP BY beneficiary.name"
		query_result = frappe.db.sql(suggested_beneficiaries_query, (self.name, self.name), as_dict=1)

		def create_beneficiary_dict(beneficiary):
			translated_hobbies = [frappe._(hobby.strip()) for hobby in beneficiary.matched_hobbies.split(',')]
			beneficiary.matched_hobbies = ', '.join(translated_hobbies)
			return {
				"beneficiary": beneficiary.name,
				"nickname": beneficiary.nickname,
				"hobbies": beneficiary.matched_hobbies,
			}
	
		suggested_beneficiaries_list = map(create_beneficiary_dict, query_result)
		

		return {"suggested_beneficiaries_list": suggested_beneficiaries_list}
	
	
	def create_activity_raven_group(self):
		# Get the workspace for the activity - ensure we have the latest value from DB
		if not self.workspace:
			self.workspace = frappe.db.get_value("Activity", self.name, "workspace")
			
		connectiam_workspace = frappe.get_doc("Connectiam Workspace", self.workspace)

		# Create a Raven Channel for the activity (Private channel)
		clean_activity_title = (self.activity_title or "").replace("\\", "_").replace("/", "_")
		raven_channel = frappe.get_doc({
			"doctype": "Raven Channel",
		#	"name": clean_activity_title+"_"+self.name,
			"type": "Private",
			"channel_name": clean_activity_title+"_"+self.name,
			"channel_description": self.activity_title or "" + "\n" + self.activity_description or "",
			"workspace": connectiam_workspace.raven_workspace,
		})
		raven_channel.insert(ignore_permissions=True)
		
		# Update the activity with the channel ID
		self.db_set('raven_channel', raven_channel.name, update_modified=False)
		frappe.db.commit()
		
		# Add the volunteer to the channel if available and has a frappe_user
		if self.organized_by_user and frappe.db.exists("User", self.organized_by_user):
			# Create a membership for the volunteer's user
			raven_member = frappe.db.get_value("Raven Channel Member", 
				{"channel_id": raven_channel.name, "user_id": self.organized_by_user}, 
				"name")
			
			if not raven_member:
				raven_member = frappe.get_doc({
					"doctype": "Raven Channel Member",
					"channel_id": raven_channel.name,
					"user_id": self.organized_by_user,
					"is_admin": True
				})
				raven_member.insert(ignore_permissions=True)
			
			# Delete Administrator's membership if it exists
			admin_member = frappe.db.get_value("Raven Channel Member", 
				{"channel_id": raven_channel.name, "user_id": "Administrator"}, 
				"name")
			
			if admin_member:
				frappe.delete_doc("Raven Channel Member", admin_member, ignore_permissions=True)

		bot_email = frappe.db.get_single_value("Connectiam Global Settings", "bot_user")
		if bot_email:
			raven_member = frappe.get_doc({
							"doctype": "Raven Channel Member",
							"channel_id": raven_channel.name,
							"user_id": bot_email,
							"is_admin": True
						})
			raven_member.insert(ignore_permissions=True)

	def change_organizer_in_raven_group(self):
		if not self.raven_channel:
			# If no channel exists yet, create one
			self.create_activity_raven_group()
			return

		# Get previous and new organizer values
		old_organized_by_id = frappe.db.get_value("Activity", self.name, "organized_by_user")
		new_organized_by_id = self.organized_by_user

		# If organizer did not actually change, nothing to do
		if old_organized_by_id == new_organized_by_id:
			return

		# Add new organizer as member (if set and not already a member)
		if new_organized_by_id and frappe.db.exists("User", new_organized_by_id):
			existing_member = frappe.db.get_value(
				"Raven Channel Member",
				{"channel_id": self.raven_channel, "user_id": new_organized_by_id},
				"name",
			)
			if not existing_member:
				raven_member = frappe.get_doc({
					"doctype": "Raven Channel Member",
					"channel_id": self.raven_channel,
					"user_id": new_organized_by_id,
					"is_admin": True,
				})
				raven_member.insert(ignore_permissions=True)

		# Remove old organizer membership if it existed and is different from new
		if old_organized_by_id and old_organized_by_id != new_organized_by_id and frappe.db.exists("User", old_organized_by_id):
			old_membership = frappe.db.get_value(
				"Raven Channel Member",
				{"channel_id": self.raven_channel, "user_id": old_organized_by_id},
				"name",
			)
			if old_membership:
				frappe.delete_doc("Raven Channel Member", old_membership, ignore_permissions=True)