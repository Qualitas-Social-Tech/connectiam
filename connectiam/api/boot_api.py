import frappe
from frappe.sessions import get as get_bootinfo

@frappe.whitelist()
def get_boot():
    """
    Safely expose bootinfo to client applications
    
    This endpoint returns the bootinfo object that is normally available to the 
    Frappe frontend. It can be used by standalone Vue.js apps or other clients
    that need access to this information.
    """
    # Check if user is authenticated
    if frappe.session.user == "Guest":
        raise frappe.PermissionError("Authentication required")
    
    # Get the bootinfo
    bootinfo = get_bootinfo()
    
    # Filter bootinfo to only include specified fields
    filtered_bootinfo = {
        "roles": bootinfo.user.get("roles", []),
        "connectiam_raven_workspace": bootinfo.get("connectiam_raven_workspace", None)
    }
    
    # Replace the full bootinfo with the filtered version
    bootinfo = filtered_bootinfo
    # Return the bootinfo - frappe.response will automatically convert to JSON
    return bootinfo 