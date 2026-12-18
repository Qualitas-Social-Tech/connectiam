# Copyright (c) 2025, QualitasSocialTech and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document
from frappe import _


class ProgramPhase(Document):
    def before_insert(self):
        logged_user = frappe.session.user
        workspace_member = frappe.get_all(
            "Connectiam Workspace Member",
            filters={"user": logged_user},
            fields=["workspace"],
        )
        if not workspace_member:
            raise frappe.ValidationError(_("You don't belong to any workspace. Cannot create this document."))
        self.workspace = workspace_member[0].workspace 