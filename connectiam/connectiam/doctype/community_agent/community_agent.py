# Copyright (c) 2024, QualitasSocialTech and contributors
# For license information, please see license.txt

from frappe.model.document import Document
import frappe
from itertools import starmap
from frappe import _

class CommunityAgent(Document):
    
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
    
    @frappe.whitelist()
    def get_participating_beneficiaries(self):
        filters = {
            "community_agent": ["=", self.name],
        }

        activities_list = frappe.get_list("Activity", filters=filters, fields=["*"])

        # Create a set to track unique beneficiaries
        unique_beneficiaries = set()
        participations_list = []
        
        for activity in activities_list:
            participations_subset = frappe.get_list(
                "Beneficiary_Activity",
                filters={
                    "activity": ["=", activity.name],
                },
                fields=["beneficiary", "activity"],
            )
            for participation in participations_subset:
                # Only add if we haven't seen this beneficiary before
                if participation.beneficiary not in unique_beneficiaries:
                    unique_beneficiaries.add(participation.beneficiary)
                    participations_list.append(participation)

        def create_child(index, it):
            current_user = frappe.session.user
            current_user_roles = frappe.get_roles(current_user)
            beneficiary_doc = frappe.get_doc(
                "Beneficiary", it.beneficiary, fields=["nickname"]
            )
            
            child = frappe.new_doc("Child Beneficiary - CA Activity")
            activity_doc = frappe.get_doc("Activity", it.activity, fields=["Title"])
            child.update(
                {
                    "idx": index + 1,
                    "name": beneficiary_doc.name + " - " + str(index),
                    "beneficiary": it.beneficiary,
                    "beneficiary_nickname": beneficiary_doc.nickname,
                    "activity_name": activity_doc.activity_title,
                    "parent": self.name,
                    "parenttype": "Community Agent",
                    "parentfield": "participating_beneficiaries",
                }
            )
            return child
            

        # starmap applies create_child function to each tuple from enumerate(participations_list)
        # enumerate creates tuples of (index, participation) which match create_child's parameters
        # filter(None, ...) removes any None results from create_child
        benef_list = starmap(create_child, enumerate(participations_list))
        benef_list = list(filter(None, benef_list))

        return {
            "beneficiaries": benef_list,
            "num_benef": len(participations_list)
        }


    @frappe.whitelist()
    def get_offered_activities(self):
        # Get all activities where this agent is assigned
        filters = {
            "community_agent": ["=", self.name],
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
                "parenttype": "Community Agent",
                "parentfield": "offered_activities",
            })
            return child

        # Create child entries for each activity
        activities = list(starmap(create_child, enumerate(activities_list)))
        activities = list(filter(None, activities))

        return {
            "activities": activities,
            "num_activities": len(activities)
        }
