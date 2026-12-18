import frappe

def boot_session(bootinfo):
    """
    Add user roles to bootinfo for quick access in frontend
    """
    if frappe.session.user and frappe.session.user != "Guest":
        # Get user roles
        user_roles = frappe.get_roles(frappe.session.user)
        bootinfo.connectiam_user_roles = user_roles 

        # Get the user's Connectiam Workspace
        workspace_member = frappe.db.get_value(
            "Connectiam Workspace Member",
            {"user": frappe.session.user},
            ["workspace"],
            as_dict=True
        )
        
        if workspace_member and workspace_member.workspace:
            # Store the workspace in bootinfo
            bootinfo.connectiam_workspace = workspace_member.workspace
            bootinfo.connectiam_workspace_display_name = frappe.db.get_value(
                "Connectiam Workspace",
                workspace_member.workspace,
                "display_name"
            )
            
            # Get the Raven workspace associated with this Connectiam workspace
            raven_workspace = frappe.db.get_value(
                "Connectiam Workspace",
                workspace_member.workspace,
                "raven_workspace"
            )
            
            if raven_workspace:
                bootinfo.connectiam_raven_workspace = raven_workspace