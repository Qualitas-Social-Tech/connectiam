# Copyright (c) 2024, QualitasSocialTech and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from itertools import starmap


class Volunteer(Document):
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
        
    def validate(self):
        self.flags.is_new_doc = self.is_new()
        
    def before_save(self):
        # Update nickname in Raven User if nickname is changed
        if not self.is_new() and self.has_value_changed('nickname'):
            self.on_nickname_changed()
            
        # Update image from Raven User if frappe_user is changed
        if self.has_value_changed('frappe_user'):
            self.update_image_from_raven_user()
            
    def on_nickname_changed(self):
        """
        Called when the nickname field is changed.
        Updates the full_name field in the corresponding Raven User document.
        """
        if not self.frappe_user or not self.nickname:
            return
            
        # Import the validation function
        from connectiam.integration_hooks.integration_hooks import is_nickname_unique_in_workspace
        
        # Check if the nickname is unique in the workspace
        if not is_nickname_unique_in_workspace(self):
            frappe.throw(_("This nickname is already in use by another user in your workspace. Please choose a different nickname."))
            
        try:
            # Check if Raven User exists for this frappe_user
            if frappe.db.exists("Raven User", self.frappe_user):
                raven_user = frappe.get_doc("Raven User", self.frappe_user)
                
                # Update the full_name field with the new nickname
                if raven_user.full_name != self.nickname:
                    raven_user.full_name = self.nickname
                    raven_user.save(ignore_permissions=True)
                    
                    frappe.log_error(
                        f"Successfully updated Raven User full_name for volunteer {self.name} to {self.nickname}",
                        "Volunteer Nickname Update Success"
                    )
                    
        except Exception as e:
            frappe.log_error(
                f"Error updating Raven User full_name for volunteer {self.name}: {str(e)}",
                "Volunteer Nickname Update Error"
            )
            
    def update_image_from_raven_user(self):
        """Update the image field from the linked Raven User's user_image field"""
        if self.frappe_user:
            # First try to get image from Raven User
            raven_user_image = frappe.db.get_value("Raven User", self.frappe_user, "user_image")
            if raven_user_image != self.image:
                self.image = raven_user_image
                
    def after_insert(self):
        # Update image from Raven User if available
        if self.frappe_user:
            self.update_image_from_raven_user()
            
    def get_image(self):
        if self.frappe_user:
            # First try to get image from Raven User
            raven_user = frappe.db.get_value("Raven User", self.frappe_user, "user_image")
            if raven_user:
                return raven_user
                
            # Fall back to regular User image
            user = frappe.get_doc("User", self.frappe_user)
            if user.user_image:
                return user.user_image
        return None

    def get_virtual_fields(self):
        return {
            "image": self.get_image
        }
        
    @frappe.whitelist()
    def get_related_beneficiaries(self):
        # Get all beneficiaries where this volunteer is assigned
        beneficiaries_list = frappe.get_list(
            "Beneficiary",
            filters={"volunteer": self.name},
            fields=["name", "nickname"]
        )

        def create_child(index, beneficiary):
            child = frappe.new_doc("Child Beneficiary - Volunteer")
            child.update({
                "idx": index + 1,
                "name": f"{beneficiary.name} - {index}",
                "beneficiary": beneficiary.name,
                "beneficiary_nickname": beneficiary.nickname,
                "parent": self.name,
                "parenttype": "Volunteer",
                "parentfield": "beneficiaries_list",
            })
            return child

        # Create child entries for each beneficiary
        beneficiaries = list(starmap(create_child, enumerate(beneficiaries_list)))
        beneficiaries = list(filter(None, beneficiaries))

        return {
            "beneficiaries": beneficiaries,
            "num_benef": len(beneficiaries)
        }


    @frappe.whitelist()
    def get_supervised_activities(self):
        # Get all activities where this volunteer is assigned
        filters = {
            "volunteer": ["=", self.name],
        }
        activities_list = frappe.get_list("Activity", filters=filters, fields=["*"])

        def create_child(index, activity):
            child = frappe.new_doc("Child CA Activity")
            # Get number of participants for this activity
            participants = frappe.get_all(
                "Beneficiary_Activity",
                filters={"activity": activity.name},
                fields=["name"]
            )
            num_participants = len(participants)
            
            child.update({
                "idx": index + 1,
                "name": f"{activity.name} - {index}",
                "activity": activity.name,
                "num_participants": num_participants,
                "parent": self.name,
                "parenttype": "Volunteer",
                "parentfield": "supervised_activities",
            })
            return child

        # Create child entries for each activity
        activities = list(starmap(create_child, enumerate(activities_list)))
        activities = list(filter(None, activities))

        return {
            "activities": activities,
            "num_activities": len(activities)
        }
    # hook that will be called by the telegram integration when this beneficiary authenticates through
    # an external chat app (telegram...)
    def on_telegram_user_verified(self, telegram_user):
        self.create_beneficiaries_chat_groups()
        
    def create_beneficiaries_chat_groups(self):
        #todo create all the telegram channels for his beneficiaries
        beneficiaries = frappe.get_list("Beneficiary", filters={"volunteer": self.name}, fields=["name"])
        for beneficiary in beneficiaries:
            beneficiary_doc = frappe.get_doc("Beneficiary", beneficiary.name)
            beneficiary_doc.create_telegram_group_with_self_and_volunteer()


def update_volunteer_image_on_raven_user_update(doc, method):
    """Update the image field of all volunteers linked to this Raven User"""
    if doc.user:
        # Find all volunteers with this frappe_user
        volunteers = frappe.get_all("Volunteer", filters={"frappe_user": doc.user}, fields=["name"])
        
        for volunteer in volunteers:
            # Get the volunteer document
            volunteer_doc = frappe.get_doc("Volunteer", volunteer.name)
            # Trigger the update_image_from_raven_user method
            volunteer_doc.update_image_from_raven_user()
            # Save the document to update the image
            volunteer_doc.save(ignore_permissions=True)
