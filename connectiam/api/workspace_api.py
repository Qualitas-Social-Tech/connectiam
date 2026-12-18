import frappe
from frappe import _

@frappe.whitelist()
def get_user_workspace_info():
    """
    Get information about the current user's workspace access and roles
    to help debug workspace switcher issues
    """
    if not frappe.session.user or frappe.session.user == "Guest":
        return {
            "success": False,
            "message": "User not logged in"
        }
    
    try:
        # Get user roles using multiple methods for redundancy
        user_roles = []
        
        # Method 1: Direct from session
        if hasattr(frappe.session, 'roles') and frappe.session.roles is not None:
            user_roles.extend(list(frappe.session.roles) if isinstance(frappe.session.roles, (list, tuple, set)) else [])
        
        # Method 2: Using get_roles function
        try:
            roles_from_function = frappe.get_roles(frappe.session.user)
            if roles_from_function is not None:
                user_roles.extend(list(roles_from_function) if isinstance(roles_from_function, (list, tuple, set)) else [])
        except Exception as e:
            frappe.log_error(f"Error getting roles with frappe.get_roles: {str(e)}")
        
        # Method 3: Direct database query
        try:
            roles_from_db = [r[0] for r in frappe.db.sql("""
                SELECT role FROM `tabHas Role`
                WHERE parent=%s AND parenttype='User'
                ORDER BY role
            """, frappe.session.user) or []]
            user_roles.extend(roles_from_db)
        except Exception as e:
            frappe.log_error(f"Error getting roles from database: {str(e)}")
        
        # Method 4: Get from User DocType directly
        try:
            user_doc = frappe.get_doc("User", frappe.session.user)
            if user_doc and hasattr(user_doc, "roles"):
                for role in user_doc.roles:
                    if hasattr(role, "role"):
                        user_roles.append(role.role)
        except Exception as e:
            frappe.log_error(f"Error getting roles from User DocType: {str(e)}")
        
        # Remove duplicates while preserving order
        seen = set()
        unique_roles = [role for role in user_roles if role and not (role in seen or seen.add(role))]
        
        # Check if user has admin roles
        admin_roles = ['Administrator', 'System Manager', "Connectia'm Administrator"]
        is_admin = any(role in unique_roles for role in admin_roles)
        
        # Special case: if user is "Administrator", always consider them admin
        if frappe.session.user == "Administrator":
            is_admin = True
            if "Administrator" not in unique_roles:
                unique_roles.append("Administrator")
        
        # Get user's current workspace
        workspace_member = frappe.db.get_value(
            "Connectiam Workspace Member",
            {"user": frappe.session.user},
            ["workspace"],
            as_dict=True
        )
        
        current_workspace = None
        if workspace_member and workspace_member.workspace:
            current_workspace = workspace_member.workspace
        
        # Get all available workspaces
        workspaces = frappe.get_all(
            "Connectiam Workspace", 
            fields=["name", "display_name"]
        )
        
        return {
            "success": True,
            "user": frappe.session.user,
            "roles": unique_roles,
            "is_admin": is_admin,
            "admin_roles_found": [role for role in unique_roles if role in admin_roles],
            "current_workspace": current_workspace,
            "available_workspaces": workspaces
        }
    except Exception as e:
        frappe.log_error(f"Error in get_user_workspace_info: {str(e)}")
        return {
            "success": False,
            "message": f"Error: {str(e)}"
        } 