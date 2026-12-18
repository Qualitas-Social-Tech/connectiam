# Copyright (c) 2024, QualitasSocialTech and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document
from frappe import _


class EntityVolunteerCommitment(Document):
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
