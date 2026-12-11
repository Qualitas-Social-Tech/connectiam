# Copyright (c) 2024, QualitasSocialTech and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class QualitativeInterview(Document):
	def validate(self):
		# Only one interview per beneficiary
		if self.is_new():
			existing = frappe.db.exists("Qualitative Interview", {"beneficiary": self.beneficiary})
			if existing:
				frappe.throw(_("There is already an existing Qualitative Interview for this beneficiary. You can view it <a href='/app/qualitative-interview/{0}'>{0}</a>").format(existing))

	def before_insert(self):
		# Assign the interview to the workspace of the user creating it
		workspace_member = frappe.get_all(
			"Connectiam Workspace Member",
			filters={"user": frappe.session.user},
			fields=["workspace"]
		)
		if not workspace_member:
			frappe.throw(_("You don't belong to any workspace. Cannot create this document."))
		self.workspace = workspace_member[0].workspace
