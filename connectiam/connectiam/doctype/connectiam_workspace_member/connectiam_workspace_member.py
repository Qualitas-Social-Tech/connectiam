# Copyright (c) 2025, QualitasSocialTech and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document


class ConnectiamWorkspaceMember(Document):
	def validate(self):
		"""Validate the document before saving"""
		self.old_workspace = None
		if self.is_new():
			return
		
		# Check if a member with the same user and workspace already exists
	
		existing_member = frappe.db.exists(
			"Connectiam Workspace Member",
			{
				"user": self.user,
				"workspace": self.workspace
			}
		)
		
		if existing_member:
			frappe.throw(f"A workspace member with user '{self.user}' already exists in this workspace.")

		# Get the old workspace value to check if it has changed
		
	
	def on_update(self):
		old_doc = frappe.get_doc("Connectiam Workspace Member", self.name)
		if old_doc.workspace != self.workspace:
			self.old_workspace = old_doc.workspace
			self.sync_raven_workspace_members()

	def after_insert(self):
		"""Handle creation of the document"""
		self.sync_raven_workspace_members()
			
	def on_trash(self):
		"""Handle document deletion"""
		self.delete_old_raven_workspace_member()
		
	def sync_raven_workspace_members(self):
		"""
		Delete all Raven Workspace Members for this user and create a new one 
		pointing to the correct Raven Workspace
		"""
	
		# Get the Raven Workspace from the Connectiam Workspace
		connectiam_workspace = frappe.get_doc("Connectiam Workspace", self.workspace)
		raven_workspace = connectiam_workspace.raven_workspace
		
		if not raven_workspace:
			frappe.msgprint(f"No Raven Workspace found for Connectiam Workspace: {self.workspace}")
			return
			
		# Create a new Raven Workspace Member
		raven_member = frappe.new_doc("Raven Workspace Member")
		raven_member.user = self.user
		raven_member.workspace = raven_workspace
		raven_member.is_admin = 0  # Default to non-admin
		try:
			raven_member.insert()
		except Exception as e:
			frappe.log_error(f"Failed to insert Raven Workspace Member: {str(e)}", "Raven Workspace Member Insert Error")
		
		frappe.msgprint(f"Created Raven Workspace Member for user {self.user} in workspace {raven_workspace}")
		
	def delete_old_raven_workspace_member(self):
		"""Delete the specific Raven Workspace Member for this user and workspace"""
		# Get the Connectiam Workspace and its associated Raven Workspace
		connectiam_workspace = frappe.get_doc("Connectiam Workspace", self.workspace)
		raven_workspace = connectiam_workspace.raven_workspace
		
		if not raven_workspace:
			return
			
		# Find the specific Raven Workspace Member for this user and workspace
		raven_member = frappe.get_all(
			"Raven Workspace Member",
			filters={
				"user": self.user,
				"workspace": raven_workspace
			},
			pluck="name"
		)
		
		# Delete the specific member if found
		if raven_member:
			frappe.delete_doc("Raven Workspace Member", raven_member[0])