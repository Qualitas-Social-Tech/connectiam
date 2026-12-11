# Copyright (c) 2025, QualitasSocialTech and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document
from frappe import _


class SurveyScheduling(Document):
    def validate(self):
        target_type = getattr(self, "target_type", None)
        if target_type == "Role":
            if not getattr(self, "target_role", None):
                frappe.throw(_("Please select a Target Role"))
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
            fields=["workspace"],
        )

        # Check if user belongs to a workspace
        if not workspace_member:
            frappe.throw(_("You don't belong to any workspace. Cannot create this document."))

        # Set the workspace field
        self.workspace = workspace_member[0].workspace

        # Set the scheduled_by field
        self.scheduled_by = logged_user

    def before_save(self):
        # Clear repeat fields if send_periodically is not checked
        if not self.send_periodically:
            self.repeat__on = None
            self.repeat_till = None
            self.monday = 0
            self.tuesday = 0
            self.wednesday = 0
            self.thursday = 0
            self.friday = 0
            self.saturday = 0
            self.sunday = 0

        # If neither start_date nor periodic schedule, clear time_to_send
        if not self.start_date and not self.send_periodically:
            self.time_to_send = None 