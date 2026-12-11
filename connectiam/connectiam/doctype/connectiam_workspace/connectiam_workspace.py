# Copyright (c) 2025, QualitasSocialTech and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document
import frappe
import secrets
import string
from raven.api.raven_channel import create_direct_message_channel


class ConnectiamWorkspace(Document):

	def after_insert(self):
		# Create a Raven Workspace with the same name and logo
		raven_workspace = frappe.new_doc("Raven Workspace")
		raven_workspace.workspace_name = self.display_name
		raven_workspace.type = "Private"
		raven_workspace.logo = self.logo
		raven_workspace.insert(ignore_permissions = True)

		# Link the Raven Workspace to this Connectiam Workspace
		self.raven_workspace = raven_workspace.name
		self.save()
		self.add_ai_bot_to_workspace()
		frappe.db.commit()

	def add_ai_bot_to_workspace(self):
		# Get the bot user from Connectiam Global Settings (permission-less)
		bot_user_email = frappe.db.get_single_value("Connectiam Global Settings", "bot_user")
		if not bot_user_email:
			return

		# Get the user document for the bot
		aibot_user = frappe.get_doc("User", bot_user_email)
		if not aibot_user:
			return
		
		# Add user as member of Raven workspace
		if self.raven_workspace:
			workspace_member = frappe.get_doc({
				"doctype": "Raven Workspace Member",
				"workspace": self.raven_workspace,
				"user": aibot_user.name,
				"is_admin": 0
			})
			workspace_member.insert(ignore_permissions=True)
		
			frappe.db.commit()
			print(f"Created Connectia'm Bot user: {aibot_user.name}")

		print(f"Created Connectiam Workspace Member for bot: {aibot_user.name}")

	def on_trash(self):
		workspace_to_delete = self.raven_workspace
		self.raven_workspace = None
		self.save()
		
		# Delete all Connectiam Workspace Members
		frappe.db.delete("Connectiam Workspace Member", {
			"workspace": self.name
		})
		
		# Delete all Raven Workspace Members that point to this workspace
		if workspace_to_delete:
			frappe.db.delete("Raven Workspace Member", {
				"workspace": workspace_to_delete
			})
			
			# Delete the Raven Workspace itself
			frappe.delete_doc("Raven Workspace", workspace_to_delete, ignore_permissions=True)
		
		frappe.db.commit()
