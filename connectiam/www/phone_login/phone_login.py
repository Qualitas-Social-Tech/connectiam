import frappe
from frappe import _

def get_context(context):
    """Handle phone login with automatic app launching"""
    token = frappe.request.args.get('token')
    
    if not token:
        frappe.throw(_("Invalid login link"))
    
    # Get stored data from cache
    cached_data = frappe.cache().get_value(f"login_link_{token}")
    if not cached_data:
        frappe.throw(_("Login link has expired or is invalid"))
    
    user = cached_data.get("user")
    expires_at = frappe.utils.get_datetime(cached_data.get("expires_at"))
    
    # Check expiry
    if frappe.utils.now_datetime() > expires_at:
        frappe.cache().delete_value(f"login_link_{token}")
        frappe.throw(_("Login link has expired"))
    
    # Set context for the template
    context.token = token
    context.user = user
    context.app_scheme = "connectiam"
    
    return context 