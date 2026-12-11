# Copyright (c) 2024, QualitasSocialTech and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document
from frappe import _

class GeneralCommunication(Document):
	def validate(self):
		# Validate target-specific required fields
		target_type = getattr(self, "target_type", None)
		if target_type == "Role":
			if not getattr(self, "target_role", None):
				frappe.throw(_("Please select a Target Role"))
			# Ensure selected role is allowed in this workspace (non-admin users)
			if frappe.session.user != "Administrator" and "System Manager" not in frappe.get_roles():
				allowed = frappe.get_all(
					"Workspace Role",
					filters={"parent": self.workspace, "parenttype": "Connectiam Workspace", "role": self.target_role},
					pluck="name",
					ignore_permissions=True,
				)
				if not allowed:
					frappe.throw(_("Selected role is not allowed in this workspace"))
		elif target_type == "Community":
			if not getattr(self, "target_community", None):
				frappe.throw(_("Please select a Target Community"))
			# Ensure community belongs to same workspace
			comm_ws = frappe.db.get_value("Community", self.target_community, "workspace")
			if comm_ws and comm_ws != self.workspace:
				frappe.throw(_("Selected community does not belong to your workspace"))
		elif target_type == "Beneficiary":
			if not getattr(self, "target_beneficiary", None):
				frappe.throw(_("Please select a Target Beneficiary"))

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
		
		self.enqueue_rq_job_communication()

	def enqueue_rq_job_communication(self):
		frappe.enqueue(
			'connectiam.connectiam.doctype.general_communication.general_communication.send_communication',
			queue='default',
			timeout=300,
			event = f'send_communication to {self.target_type}',
			communication_dict = self.as_dict()
		)
		
		
def send_communication(communication_dict):
	from raven.api.raven_channel import create_direct_message_channel

	# Convert dict back to document-like object
	communication = frappe._dict(communication_dict)
	
	bot_user = frappe.db.get_single_value("Connectiam Global Settings", "bot_user")
	if not bot_user:
		frappe.log_error("No bot_user configured in Connectiam Global Settings", "General Communication")
		return
	
	# Store current user and language to restore later
	current_user = frappe.session.user
	current_lang = frappe.local.lang
	
	workspace = communication.workspace
	target_users = []

	if communication.target_type == "Role":
		role_name = communication.get("target_role")
		workspace_users = frappe.get_all("Connectiam Workspace Member", filters={"workspace": workspace}, pluck="user")
		role_users = frappe.get_all("Has Role", filters={"role": role_name, "parenttype": "User"}, pluck="parent")
		target_users = list(set(workspace_users).intersection(set(role_users)))
		target_users = [u for u in target_users if frappe.db.get_value("User", u, "enabled")]
	elif communication.target_type == "Community":
		community_name = communication.get("target_community")
		beneficiary_names = frappe.get_all("Child Beneficiary - Community", filters={"parent": community_name}, pluck="beneficiary")
		if beneficiary_names:
			beneficiary_users = frappe.get_all("Beneficiary", filters={"name": ("in", beneficiary_names)}, fields=["frappe_user", "workspace"])
			target_users = [b.get("frappe_user") for b in beneficiary_users if b.get("frappe_user") and b.get("workspace") == workspace and frappe.db.get_value("User", b.get("frappe_user"), "enabled")]
	elif communication.target_type == "Beneficiary":
		beneficiary = communication.get("target_beneficiary")
		user_id = frappe.db.get_value("Beneficiary", beneficiary, "frappe_user")
		if user_id and frappe.db.get_value("User", user_id, "enabled"):
			target_users = [user_id]
	
	for user in target_users:
		# Check if a Raven User exists with name user
		if not frappe.db.exists("Raven User", user):
			continue
		try:
			frappe.set_user(current_user)
			# Get the user's language preference
			user_language = frappe.db.get_value("User", user, "language")
			if user_language:
				frappe.local.lang = user_language
			else:
				frappe.local.lang = "en"  # Default to English if no preference set
			
			# Create message text in the user's language
			message_text = f'{_("Coordination team just sent this communication")}:<br><br>\n\n{communication.message}'
			
			frappe.set_user(bot_user)
			channel_id = create_direct_message_channel(user)
		except Exception as e:
			frappe.log_error(f"Error creating channel for {user}: {str(e)}", "General Communication")
			continue
		
		if channel_id:
			try:
				# Create Raven Message directly with ignore_permissions
				message_doc = frappe.get_doc({
					"doctype": "Raven Message",
					"channel_id": channel_id,
					"text": message_text,
					"content": message_text,
					"message_type": "Text",
					"is_reply": False
				})
				message_doc.insert()
				frappe.db.commit()
			except Exception as e:
				frappe.log_error(f"Error sending message to {user}: {str(e)}", "General Communication")
				continue
		
	# Restore original user session and language
	frappe.set_user(current_user)
	frappe.local.lang = current_lang

	
	