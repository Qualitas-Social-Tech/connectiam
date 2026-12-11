import frappe
import random
import string
import secrets
import os
import time
from frappe.translate import print_language
from frappe import _

def on_chat_user_doctype_trashed(doc, method):
    """Hook specifically for new chats user doctype creation, for example Beneficiary or Volunteer"""
    
    frappe_user = doc.frappe_user
    doc.frappe_user = None
    doc.save(ignore_permissions=True)

    workspace_members = frappe.get_all("Connectiam Workspace Member", filters={"user": doc.frappe_user}, pluck="name")
    for member in workspace_members:
        frappe.delete_doc("Connectiam Workspace Member", member, ignore_permissions=True)
    
    # HERE
    # Delete Raven Workspace Member entries for this user
    raven_members = frappe.get_all(
        "Raven Workspace Member", filters={"user": frappe_user}, pluck="name"
    )
    for member in raven_members:
        frappe.delete_doc("Raven Workspace Member", member, ignore_permissions=True)

    # Delete the raven user
    frappe.delete_doc("Raven User", doc.frappe_user, ignore_permissions=True)

    # Delete the frappe user
    frappe.delete_doc("User", frappe_user,ignore_permissions=True)
   
    print(f"Deleted Frappe user: {frappe_user}")

def on_chat_user_doctype_updated(doc, method):
    pass
   
def is_nickname_unique_in_workspace(doc):
    """
    Check if the nickname is unique across Beneficiary, Volunteer, and Coordinator doctypes
    in the same workspace as the current user.
    
    Args:
        doc: The document being created/updated
        
    Returns:
        bool: True if nickname is unique, False if it already exists
    """
    # Get current user's workspaces
    user_workspaces = frappe.get_all(
        "Connectiam Workspace Member", 
        filters={"user": frappe.session.user},
        pluck="workspace"
    )
    
    if not user_workspaces:
        # If no workspaces found, we can't perform the check properly
        return True
    
    # For each doctype, check if the nickname exists in any of the user's workspaces
    doctypes_to_check = ["Beneficiary", "Volunteer", "Coordinator", "Dynamizer", "Referent"]
    
    for doctype in doctypes_to_check:
        # Skip checking the current document if it's an update
        if doctype == doc.doctype and doc.name:
            filters = {
                "nickname": doc.nickname,
                "workspace": ["in", user_workspaces],
                "name": ["!=", doc.name]
            }
        else:
            filters = {
                "nickname": doc.nickname,
                "workspace": ["in", user_workspaces]
            }
        
        existing_docs = frappe.get_all(doctype, filters=filters, limit=1)
        
        if existing_docs:
            return False
    
    return True


def on_chat_user_doctype_created(doc, method):
    """Hook specifically for new chats user doctype creation, for example Beneficiary or Volunteer"""
    
    # Check if nickname is unique in the workspace
    if not is_nickname_unique_in_workspace(doc):
        frappe.throw(_("Nickname '{0}' is already in use by another Beneficiary, Volunteer, Coordinator, Dynamizer, or Referent in the same workspace. Please choose a different nickname.").format(doc.nickname))
    
    # Create a new Frappe User
    random_password = ''.join(random.choices(string.ascii_letters + string.digits, k=12))
    if doc.doctype == "Volunteer":
        specific_role = "Volunteer"
    elif doc.doctype == "Coordinator":
        specific_role = "Coordinator"
    elif doc.doctype == "Dynamizer":
        specific_role = "Dynamizer"
    elif doc.doctype == "Referent":
        specific_role = "Referent"
    else:
        specific_role = "Beneficiary"
 
    # Only send welcome email for non-beneficiary users
    send_welcome_email = 1 if specific_role != "Beneficiary" else 0
    
    new_user = frappe.get_doc({
        "doctype": "User",
        "email": doc.email_address,
        "first_name": doc.nickname,
        "last_name":"",
        #"username": doc.nickname,
        "send_welcome_email": send_welcome_email,
        "enabled": 1,
        "new_password": random_password,
        "roles": [{"role": "Raven User"},{"role":specific_role}],
        "language": "es",  # Spanish from Spain
        "logout_all_sessions": 0,
        #"mobile_no": mobile_number,
    })

    # Use the print_language context manager to ensure welcome email is sent in Spanish
    with print_language("es"):
        new_user.insert(ignore_permissions=True)
    
    

    # Use enqueue_after_commit to save the frappe user to the doc after transaction is complete
    frappe.enqueue(
        'connectiam.integration_hooks.integration_hooks.assign_user_to_document',
        doctype=doc.doctype,
        docname=doc.name,
        user_name=new_user.name,
        queue='short',
        timeout=300,
        enqueue_after_commit=True
    )

    print(f"Created Frappe user: {new_user.name}")
    frappe.db.commit()
    return True

def assign_user_to_document(doctype, docname, user_name):
    """Assign the frappe user to the document after ensuring both exist"""
    try:
        # Check if both the document and user exist
        if frappe.db.exists(doctype, docname) and frappe.db.exists("User", user_name):
            # Get the document and update the frappe_user field
            doc = frappe.get_doc(doctype, docname)
            doc.frappe_user = user_name
            doc.save(ignore_permissions=True)
            frappe.db.commit()
            print(f"Assigned user {user_name} to {doctype} {docname}")
    except Exception as e:
        frappe.log_error(f"Error assigning user {user_name} to {doctype} {docname}: {str(e)}", "User Assignment")

def generate_unique_code():
    code = ''.join(random.choices(string.ascii_letters + string.digits, k=8))
    # Check if code already exists - this is now safe because it's within the transaction
    existing = frappe.db.exists("Telegram User", {"user_verification_code": code})
    if existing:
        return generate_unique_code()  # Recursively try again if code exists
    return code


def on_user_trashed(doc, method):
    workspace_members = frappe.get_all("Connectiam Workspace Member", filters={"user": doc.name}, pluck="name")
    for member in workspace_members:
        frappe.delete_doc("Connectiam Workspace Member", name = member, ignore_permissions = True)


def on_user_after_insert(doc, method):
    """
    Create a Connectiam Workspace Member for the newly created user in the creator's workspace.
    Avoid duplicates if the user already has any membership.
    """
    try:
        # If the new user already has any membership, exit
        if frappe.db.exists("Connectiam Workspace Member", {"user": doc.name}):
            return

        creator = frappe.session.user
        if not creator or creator == "Guest":
            return

        creator_membership = frappe.get_all(
            "Connectiam Workspace Member",
            filters={"user": creator},
            fields=["workspace"],
            limit=1,
        )
        if not creator_membership:
            return

        workspace = creator_membership[0].workspace
        if not workspace:
            return

        # Enqueue creation after commit; double-check inside the job
        frappe.enqueue(
            'connectiam.bot_setup.create_workspace_member_for_user',
            user=doc.name,
            workspace=workspace,
            queue='short',
            timeout=300,
            enqueue_after_commit=True,
        )
    except Exception as e:
        frappe.log_error(f"Error in on_user_after_insert for user {doc.name}: {str(e)}", "User After Insert Hook")