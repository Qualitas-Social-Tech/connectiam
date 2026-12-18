import frappe
import secrets
import string
from raven.api.raven_channel import create_direct_message_channel

def setup_ai_bot():
    """
    Setup AI Bot role and Connectia'm Bot user
    To be called after migration or from a scheduled job
    """
    create_ai_bot_role()
    create_connectiam_bot_user()

def create_ai_bot_role():
    """Create the AI Bot role if it doesn't exist"""
    try:
        if not frappe.db.exists("Role", "AI Bot"):
            role = frappe.get_doc({
                "doctype": "Role",
                "role_name": "AI Bot",
                "desk_access": 1,
                "is_custom": 1,
                "disabled": 0
            })
            role.insert(ignore_permissions=True)
            frappe.db.commit()
            print("Created 'AI Bot' role")
    except Exception as e:
        print(f"Error creating AI Bot role: {str(e)}")

def create_connectiam_bot_user():
    """Create the Connectia'm Bot user if it doesn't exist"""
    try:
        bot_email = "connectiambot@example.com"
        bot_user_created = False
        
        if not frappe.db.exists("User", bot_email):
            # Generate a complex password
            password_length = 32
            password_chars = string.ascii_letters + string.digits + string.punctuation
            password = ''.join(secrets.choice(password_chars) for _ in range(password_length))
            
            user = frappe.get_doc({
                "doctype": "User",
                "email": bot_email,
                "first_name": "Connectia'm",
                "last_name": "Bot",
                "send_welcome_email": 0,
                "enabled": 1,
                "new_password": password,
                "roles": [
                    {"role": "Raven User"},
                    {"role": "AI Bot"}
                ]
            })
            user.insert(ignore_permissions=True)
            
            # Add user as member of default Raven workspace
            workspace_member = frappe.get_doc({
                "doctype": "Raven Workspace Member",
                "workspace": "Raven",
                "user": user.name,
                "is_admin": 0
            })
            workspace_member.insert(ignore_permissions=True)
            
            frappe.db.commit()
            print(f"Created Connectia'm Bot user: {user.name}")
            bot_user_created = True
        else:
            print("Connectia'm Bot user already exists")
            
        # Update Connectiam Global Settings with the bot user reference (permission-less write)
        if frappe.db.exists("Connectiam Global Settings"):
            current_bot = frappe.db.get_single_value("Connectiam Global Settings", "bot_user")
            if not current_bot or bot_user_created:
                frappe.db.set_single_value("Connectiam Global Settings", "bot_user", bot_email)
                frappe.db.commit()
                print(f"Updated Connectiam Global Settings with bot user: {bot_email}")
    except Exception as e:
        print(f"Error creating Connectia'm Bot user: {str(e)}")

def create_dm_with_bot(user_doc):
    """
    Create a DM channel between user and Connectia'm Bot
    """
    try:
        # Check if the user has Raven User role
        has_raven_role = False
        for role in user_doc.roles:
            if role.role == "Raven User":
                has_raven_role = True
                break
        
        if not has_raven_role:
            return
        
        # Get the bot user (permission-less)
        bot_email = frappe.db.get_single_value("Connectiam Global Settings", "bot_user")

        if not bot_email or not frappe.db.exists("User", bot_email):
            return
        
        # Check if a channel already exists
        user_id = user_doc.name
        bot_id = bot_email
        
        if user_id == bot_id:
            return
        
        # First check if the channel already exists
        channel_name = frappe.db.get_value(
            "Raven Channel",
            filters={
                "is_direct_message": 1,
                "channel_name": [
                    "in",
                    [user_id + " _ " + bot_id, bot_id + " _ " + user_id],
                ],
            },
            fieldname="name",
        )
        
        if channel_name:
            return
        
        # Temporarily impersonate the bot to create the DM channel
        original_user = frappe.session.user
        try:
            frappe.set_user(bot_email)
            channel_name = create_direct_message_channel(user_id)
            frappe.db.commit()
            print(f"Created DM channel between {user_id} and Connectia'm Bot")
        finally:
            frappe.set_user(original_user)
    except Exception as e:
        print(f"Error creating DM channel: {str(e)}")

def on_user_save(doc, method):
    """
    Hook called when a user is saved (on_update).
    Responsibility: ensure DM with bot only. No workspace membership changes here.
    """
    create_dm_with_bot(doc)


def create_workspace_member_for_user(user, workspace):
    """Create a workspace membership for a user after ensuring the user exists"""
    try:
        # Check if the user exists now
        if frappe.db.exists("User", user):
            # Check if user is already member of this specific Connectiam Workspace
            has_membership_in_this_workspace = frappe.db.exists(
                "Connectiam Workspace Member", {"user": user, "workspace": workspace}
            )

            # If no membership in this workspace, ensure the user doesn't already belong to any other workspace
            if not has_membership_in_this_workspace:
                if frappe.db.exists("Connectiam Workspace Member", {"user": user}):
                    # Already belongs to a different workspace; do not create a new membership
                    return
                # Create Connectiam workspace membership in the provided workspace
                connectiam_workspace_member = frappe.get_doc({
                    "doctype": "Connectiam Workspace Member",
                    "user": user,
                    "workspace": workspace
                })
                connectiam_workspace_member.insert(ignore_permissions=True)

            # Mirror membership in linked Raven Workspace (if any)
            raven_workspace = frappe.db.get_value(
                "Connectiam Workspace", workspace, "raven_workspace"
            )
            if raven_workspace and not frappe.db.exists(
                "Raven Workspace Member", {"user": user, "workspace": raven_workspace}
            ):
                raven_workspace_member = frappe.get_doc({
                    "doctype": "Raven Workspace Member",
                    "workspace": raven_workspace,
                    "user": user,
                    "is_admin": 0,
                })
                raven_workspace_member.insert(ignore_permissions=True)

            frappe.db.commit()
    except Exception as e:
        frappe.log_error(f"Error creating workspace member for {user}: {str(e)}", "Workspace Member Creation")

def create_default_connectiam_workspace():
    """Create the default Connectia'm workspace if it doesn't exist"""
    try:
        workspace_name = "Connectia'm"
        
        if not frappe.db.exists("Connectiam Workspace", {"display_name": workspace_name}):
            workspace = frappe.get_doc({
                "doctype": "Connectiam Workspace",
                "display_name": workspace_name
            })
            workspace.insert(ignore_permissions=True)
            frappe.db.commit()
            print(f"Created default Connectia'm workspace: {workspace.name}")
        else:
            print("Default Connectia'm workspace already exists")
    except Exception as e:
        print(f"Error creating default Connectia'm workspace: {str(e)}")

def after_migrate():
    """
    Hook called after migration to run the AI bot setup
    """
    try:
        # Defer execution to avoid migration issues
        frappe.db.commit()
        
        # Schedule the bot setup for later execution
        frappe.enqueue(
            "connectiam.bot_setup.setup_ai_bot",
            queue="long",
            timeout=1500,
            event = 'scheduled_setup_ai_bot',
            job_name='connectiam.bot_setup.setup_ai_bot',
        )
        print("Scheduled AI Bot setup to run after migration")

        # Schedule the default workspace creation
        frappe.enqueue(
            "connectiam.bot_setup.create_default_connectiam_workspace",
            queue="long",
            timeout=1500,
            event='scheduled_create_default_workspace',
            job_name='connectiam.bot_setup.create_default_connectiam_workspace',
        )
        print("Scheduled default Connectia'm workspace creation to run after migration")

    except Exception as e:
        print(f"Error scheduling AI Bot setup: {str(e)}") 