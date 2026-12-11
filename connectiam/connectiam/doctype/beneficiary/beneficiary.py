# Copyright (c) 2024, QualitasSocialTech and contributors
# For license information, please see license.txt


import os
import dateutil
import frappe
from frappe import _
from connectiam.permissions import get_user_workspace
from frappe.model.document import Document
from frappe.utils import getdate, get_datetime
from frappe.workflow.doctype.workflow.workflow import Workflow


class Beneficiary(Document):
    def onload(self):
        pass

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
                        f"Successfully updated Raven User full_name for beneficiary {self.name} to {self.nickname}",
                        "Beneficiary Nickname Update Success"
                    )
                    
        except Exception as e:
            frappe.log_error(
                f"Error updating Raven User full_name for beneficiary {self.name}: {str(e)}",
                "Beneficiary Nickname Update Error"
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
    
    def on_trash(self):
        # Delete activity participations
        beneficiary_activities = frappe.get_all("Beneficiary_Activity", filters={"beneficiary": self.name}, fields=["name"])
        for ba in beneficiary_activities:
            frappe.delete_doc("Beneficiary_Activity", ba.name, ignore_permissions=True)

        # Delete any Survey_User records linked to this beneficiary
        survey_users = frappe.get_all("Survey_User", 
            filters={
                "user_document": self.name,
                "user_doctype": "Beneficiary"
            }, 
            fields=["name"]
        )
        for su in survey_users:
            frappe.delete_doc("Survey_User", su.name, ignore_permissions=True)
 
    @property
    def age(self):
        """Time elapsed since the date of birth (years, months, days), or None if unknown."""
        return dateutil.relativedelta.relativedelta(getdate(), getdate(self.dob)) if self.dob else None


    @frappe.whitelist()
    def get_assigned_activities(self):
        # Modified filters to only include active assignments
        filters = {
            "beneficiary": self.name,
            "status": ["in", ["Recommended", "Accepted", "Prescribed", "Joined"]]
        }
        beneficiary_in_activity_list = frappe.get_list(
            "Beneficiary_Activity", filters=filters, fields=["*"]
        )
        def create_dict(it):
            if not frappe.db.exists("Activity", it.activity):
                return
            activity_doc = frappe.get_doc("Activity", it.activity)
            return {
                "title": activity_doc.activity_title,
                "activity": it.activity,
                "start_date": activity_doc.activity_start,
                "status": it.status,
                "attendance_status": it.attendance_status,
                "absence_reason": it.absence_reason,
            }

        result = filter(None, map(create_dict, beneficiary_in_activity_list))
        return {"assigned_activities": result}

    @frappe.whitelist()
    def get_recommended_activities(self):
        # Restrict to current user's workspace
        user_workspace = get_user_workspace(frappe.session.user)
        if not user_workspace:
            return {"activities": []}

        

        query_ben_interests = f"""
        SELECT DISTINCT taii.item
        FROM tabBeneficiary tb
        INNER JOIN `tabChild Hobby` tcaii  ON
              tcaii.parent = tb.name
        INNER JOIN `tabHobby` taii   ON
              tcaii.hobby = taii.name
        WHERE
          tb.name ='{self.name}';
        """
        ben_hobbies_result = frappe.db.sql(query_ben_interests, as_list=1)
  
        if len(ben_hobbies_result) == 0:
            return {"activities": []}
        
        # get recommended activities matching hobbies on both activity and beneficiary
        query_recommended_activities = f"""
              SELECT
                ta.*,
                GROUP_CONCAT(activity_hobby.item SEPARATOR ', ') as hobbies,
                ta.capacity as total_capacity,
                (
                    SELECT COUNT(*)
                    FROM `tabBeneficiary_Activity` ba
                    WHERE ba.activity = ta.name
                    AND ba.status IN ('Recommended', 'Accepted', 'Prescribed', 'Joined')
                ) as current_assignments
              FROM
                tabActivity ta
              INNER JOIN
                `tabChild Hobby` child_activity_hobby ON child_activity_hobby.parent = ta.name
              INNER JOIN
                `tabHobby` activity_hobby ON child_activity_hobby.hobby = activity_hobby.name
              WHERE
                  ta.activity_start > CURDATE() AND
                  (
                      ta.name NOT IN (
                          SELECT benef_activ.activity
                          FROM `tabBeneficiary_Activity` benef_activ
                          WHERE benef_activ.beneficiary ='{self.name}'
                      )
                      OR ta.name IN (
                          SELECT benef_activ.activity
                          FROM `tabBeneficiary_Activity` benef_activ
                          WHERE benef_activ.beneficiary = '{self.name}'
                          AND benef_activ.status IN ('Unregistered', 'Rejected')
                      )
                  )
        """

        # Filter by the user's Connectiam Workspace
        query_recommended_activities = (
            query_recommended_activities + f" AND ta.workspace = {frappe.db.escape(user_workspace)}"
        )

     
        query_recommended_activities = query_recommended_activities + "and ("

        #  select only the activities with hobbies that the person is interested in
        for idx, interest in enumerate(ben_hobbies_result):
            if idx == 0:
                query_recommended_activities = (
                    query_recommended_activities + f"activity_hobby.item ='{interest[0]}'"
                )
            else:
                query_recommended_activities = (
                    query_recommended_activities + f" or activity_hobby.item ='{interest[0]}'"
                )
        		
        if len(ben_hobbies_result) > 0:
            query_recommended_activities = query_recommended_activities + ")"
            
        query_recommended_activities = (
            query_recommended_activities + " GROUP BY ta.name"
        )

        query_result = frappe.db.sql(query_recommended_activities, as_dict=1)
       
        def create_dict(it):
            translated_hobbies = [frappe._(hobby.strip()) for hobby in it.hobbies.split(',')]
            it.hobbies = ', '.join(translated_hobbies)
            
            # Calculate available places
            total_capacity = int(it.total_capacity) if it.total_capacity else 0
            current_assignments = int(it.current_assignments) if it.current_assignments else 0
            available_places = max(0, total_capacity - current_assignments) if total_capacity > 0 else '-'
            
            return {
                "start_date": it.activity_start,
                "activity": it.name,
                "title": it.activity_title,
                "interests": it.hobbies,
                "available_places": available_places  # Changed from capacity to available_places
            }

        result = map(create_dict, query_result)
        return {"activities": result}
    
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
    def generate_support_plan(self):
        """Generate a support plan for the beneficiary based on their profile information"""
        
        # Gather relevant information about the beneficiary
        age_info = self.age
        age_years = age_info.years if age_info else 0
        
        lives_alone = self.lives_alone == "Yes"
        has_smart_device = self.has_a_smart_device == "Has a smart device"
        
        # Get hobbies
        hobbies = []
        if self.hobbies:
            for hobby_row in self.hobbies:
                hobby_doc = frappe.get_doc("Hobby", hobby_row.hobby)
                hobbies.append(hobby_doc.name)
        
        # Get community access challenges
        challenges = []
        if self.difficulties_in_accessing_community_environments:
            for challenge_row in self.difficulties_in_accessing_community_environments:
                challenge_doc = frappe.get_doc("Community Access Challenge", challenge_row.challenge)
                challenges.append(challenge_doc.name)
        
        # Generate support plan
        support_plan = f"# Pla de Suport per a {self.nickname}\n\n"
        
        # Basic information
        support_plan += "## Informació Bàsica\n"
        support_plan += f"- Edat: {age_years} anys\n"
        support_plan += f"- Viu sol/a: {'Sí' if lives_alone else 'No'}\n"
        support_plan += f"- Té dispositiu intel·ligent: {'Sí' if has_smart_device else 'No'}\n"
        
        # Challenges and recommendations
        support_plan += "\n## Reptes Identificats\n"
        
        if challenges:
            for challenge in challenges:
                support_plan += f"- {challenge}\n"
        else:
            support_plan += "- No s'han identificat reptes específics d'accés\n"
        
        if lives_alone:
            support_plan += "- Risc d'aïllament social per viure sol/a\n"
        
        if not has_smart_device:
            support_plan += "- Connectivitat digital limitada\n"
            
        # Support recommendations
        support_plan += "\n## Recomanacions de Suport\n"
        
        # Social connection
        support_plan += "\n### Connexió Social\n"
        if lives_alone:
            support_plan += "- Seguiment regular del voluntari, almenys un cop per setmana\n"
            support_plan += "- Fomentar la participació en activitats grupals per establir connexions socials\n"
            support_plan += "- Considerar la connexió amb centres comunitaris locals per a suport addicional\n"
        else:
            support_plan += "- Seguiment mensual del voluntari\n"
            support_plan += "- Fomentar la participació en activitats socials basades en els seus interessos\n"
            
        # Digital inclusion
        support_plan += "\n### Inclusió Digital\n"
        if not has_smart_device:
            support_plan += "- Proporcionar informació sobre programes d'alfabetització digital\n"
            support_plan += "- Considerar la derivació a programes que ofereixen dispositius subvencionats\n"
            support_plan += "- Compartir materials impresos per a recursos i informació importants\n"
        else:
            support_plan += "- Assegurar que tingui accés a aplicacions i serveis rellevants\n"
            support_plan += "- Comprovar si necessita formació addicional per a eines digitals\n"
            
        # Activities based on hobbies
        support_plan += "\n### Activitats Recomanades\n"
        if hobbies:
            support_plan += "Basat en els interessos expressats en: " + ", ".join(hobbies) + "\n"
            support_plan += "- Connectar amb grups locals relacionats amb aquests interessos\n"
            support_plan += "- Recomanar esdeveniments comunitaris alineats amb aquests interessos\n"
        else:
            support_plan += "- Explorar possibles interessos i aficions a través de la conversa\n"
            support_plan += "- Introduir a diverses activitats comunitàries per descobrir preferències\n"
            
        # Follow-up plan
        support_plan += "\n## Pla de Seguiment\n"
        support_plan += "- Revisar el pla de suport cada 3 mesos\n"
        support_plan += "- Ajustar les recomanacions segons les necessitats i circumstàncies canviants\n"
        support_plan += "- Documentar el progrés i la participació en les activitats recomanades\n"
        
        return support_plan


def get_timeline_data(doctype, name):
    """
    Returns number of changes made to a beneficiary's profile by date (query to tabVersion table)
    """
    beneficiary_timeline_data = dict(
        frappe.db.sql(
            """
        SELECT
            unix_timestamp(CAST(modified AS DATE)), count(*)
        FROM
            tabVersion
        WHERE
            ref_doctype = 'Beneficiary' and
            docname = %s and
            modified > date_sub(curdate(), interval 1 year)
        GROUP BY CAST(modified AS DATE);""",
            name,
        )
    )

    return beneficiary_timeline_data


@frappe.whitelist()
def get_beneficiari_interests(beneficiary):
    beneficiary_doc = frappe.get_doc("Beneficiary", beneficiary)

    if beneficiary:
        return {"interests": beneficiary_doc.interests}

    return {"interests": []}


def update_beneficiary_image_on_raven_user_update(doc, method):
    """Update the image field of all beneficiaries linked to this Raven User"""
    if doc.user:
        # Find all beneficiaries with this frappe_user
        beneficiaries = frappe.get_all("Beneficiary", filters={"frappe_user": doc.user}, fields=["name"])
        
        for beneficiary in beneficiaries:
            # Get the beneficiary document
            beneficiary_doc = frappe.get_doc("Beneficiary", beneficiary.name)
            # Trigger the update_image_from_raven_user method
            beneficiary_doc.update_image_from_raven_user()
            # Save the document to update the image
            beneficiary_doc.save(ignore_permissions=True)


@frappe.whitelist()
def assign_survey_to_beneficiary(beneficiary: str, survey: str):
    """Create a Survey_User assignment for the given beneficiary and survey.

    Returns a JSON-serializable dict with:
    - ok: True on success
    - already_exists: True if an assignment already exists
    - survey_user: name of the created assignment (when ok)
    - error: error message (when applicable)
    """
    try:
        if not beneficiary or not survey:
            return {"error": _("Missing required parameters")}

        if not frappe.db.exists("Beneficiary", beneficiary):
            return {"error": _("Beneficiary not found")}
        if not frappe.db.exists("Survey", survey):
            return {"error": _("Survey not found")}

        # Determine workspace: prefer Beneficiary's workspace, fallback to current user's
        beneficiary_workspace = frappe.db.get_value("Beneficiary", beneficiary, "workspace")
        workspace = beneficiary_workspace or get_user_workspace(frappe.session.user)

        doc = frappe.get_doc({
            "doctype": "Survey_User",
            "user_doctype": "Beneficiary",
            "user_document": beneficiary,
            "beneficiary": beneficiary,
            "survey": survey,
            "workspace": workspace,
            "date_assigned": get_datetime(),
        })

        # Insert with elevated perms as requested
        doc.insert(ignore_permissions=True)
        frappe.db.commit()
        return {"ok": True, "survey_user": doc.name}
    except Exception:
        frappe.log_error(title="assign_survey_to_beneficiary failed", message=frappe.get_traceback())
        return {"error": _("Failed to assign survey")}
