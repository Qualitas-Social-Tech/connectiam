# Copyright (c) 2025, QualitasSocialTech and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from itertools import starmap


class Dynamizer(Document):
    def before_insert(self):
        logged_user = frappe.session.user
        workspace_member = frappe.get_all(
            "Connectiam Workspace Member",
            filters={"user": logged_user},
            fields=["workspace"],
        )
        if not workspace_member:
            frappe.throw(_("You don't belong to any workspace. Cannot create this document."))
        self.workspace = workspace_member[0].workspace

    def validate(self):
        self.flags.is_new_doc = self.is_new()

    def before_save(self):
        if not self.is_new() and self.has_value_changed("nickname"):
            self.on_nickname_changed()
        if self.has_value_changed("frappe_user"):
            self.update_image_from_raven_user()

    def on_nickname_changed(self):
        if not self.frappe_user or not self.nickname:
            return
        from connectiam.integration_hooks.integration_hooks import (
            is_nickname_unique_in_workspace,
        )
        if not is_nickname_unique_in_workspace(self):
            frappe.throw(
                _(
                    "This nickname is already in use by another user in your workspace. Please choose a different nickname."
                )
            )
        try:
            if frappe.db.exists("Raven User", self.frappe_user):
                raven_user = frappe.get_doc("Raven User", self.frappe_user)
                if raven_user.full_name != self.nickname:
                    raven_user.full_name = self.nickname
                    raven_user.save(ignore_permissions=True)
                    frappe.log_error(
                        f"Successfully updated Raven User full_name for dynamizer {self.name} to {self.nickname}",
                        "Dynamizer Nickname Update Success",
                    )
        except Exception as e:
            frappe.log_error(
                f"Error updating Raven User full_name for dynamizer {self.name}: {str(e)}",
                "Dynamizer Nickname Update Error",
            )

    def update_image_from_raven_user(self):
        if self.frappe_user:
            raven_user_image = frappe.db.get_value(
                "Raven User", self.frappe_user, "user_image"
            )
            if raven_user_image != self.image:
                self.image = raven_user_image

    def after_insert(self):
        if self.frappe_user:
            self.update_image_from_raven_user()

    def get_image(self):
        if self.frappe_user:
            raven_user = frappe.db.get_value(
                "Raven User", self.frappe_user, "user_image"
            )
            if raven_user:
                return raven_user
            user = frappe.get_doc("User", self.frappe_user)
            if user.user_image:
                return user.user_image
        return None

    def get_virtual_fields(self):
        return {"image": self.get_image}

    @frappe.whitelist()
    def get_related_beneficiaries(self):
        beneficiaries_list = frappe.get_list(
            "Beneficiary", filters={"volunteer": self.name}, fields=["name", "nickname"]
        )

        def create_child(index, beneficiary):
            child = frappe.new_doc("Child Beneficiary - Volunteer")
            child.update(
                {
                    "idx": index + 1,
                    "name": f"{beneficiary.name} - {index}",
                    "beneficiary": beneficiary.name,
                    "beneficiary_nickname": beneficiary.nickname,
                    "parent": self.name,
                    "parenttype": "Dynamizer",
                    "parentfield": "beneficiaries_list",
                }
            )
            return child

        beneficiaries = list(starmap(create_child, enumerate(beneficiaries_list)))
        beneficiaries = list(filter(None, beneficiaries))
        return {"beneficiaries": beneficiaries, "num_benef": len(beneficiaries)}

    @frappe.whitelist()
    def get_supervised_activities(self):
        filters = {"volunteer": ["=", self.name]}
        activities_list = frappe.get_list("Activity", filters=filters, fields=["*"])

        def create_child(index, activity):
            child = frappe.new_doc("Child CA Activity")
            participants = frappe.get_all(
                "Beneficiary_Activity", filters={"activity": activity.name}, fields=["name"]
            )
            num_participants = len(participants)
            child.update(
                {
                    "idx": index + 1,
                    "name": f"{activity.name} - {index}",
                    "activity": activity.name,
                    "num_participants": num_participants,
                    "parent": self.name,
                    "parenttype": "Dynamizer",
                    "parentfield": "supervised_activities",
                }
            )
            return child

        activities = list(starmap(create_child, enumerate(activities_list)))
        activities = list(filter(None, activities))
        return {"activities": activities, "num_activities": len(activities)}


def update_dynamizer_image_on_raven_user_update(doc, method):
    if doc.user:
        dynamizers = frappe.get_all(
            "Dynamizer", filters={"frappe_user": doc.user}, fields=["name"]
        )
        for dynamizer in dynamizers:
            dynamizer_doc = frappe.get_doc("Dynamizer", dynamizer.name)
            dynamizer_doc.update_image_from_raven_user()
            dynamizer_doc.save(ignore_permissions=True)


