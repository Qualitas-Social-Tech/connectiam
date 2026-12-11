# Copyright (c) 2025, QualitasSocialTech and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from itertools import starmap


class Coordinator(Document):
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
                        f"Successfully updated Raven User full_name for coordinator {self.name} to {self.nickname}",
                        "Coordinator Nickname Update Success"
                    )
                    
        except Exception as e:
            frappe.log_error(
                f"Error updating Raven User full_name for coordinator {self.name}: {str(e)}",
                "Coordinator Nickname Update Error"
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


def update_coordinator_image_on_raven_user_update(doc, method):
    """Update the image field of all coordinators linked to this Raven User"""
    if doc.user:
        # Find all coordinators with this frappe_user
        coordinators = frappe.get_all("Coordinator", filters={"frappe_user": doc.user}, fields=["name"])
        
        for coordinator in coordinators:
            # Get the coordinator document
            coordinator_doc = frappe.get_doc("Coordinator", coordinator.name)
            # Trigger the update_image_from_raven_user method
            coordinator_doc.update_image_from_raven_user()
            # Save the document to update the image
            coordinator_doc.save(ignore_permissions=True)