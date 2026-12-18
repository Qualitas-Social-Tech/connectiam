import frappe


@frappe.whitelist()
def is_current_user_dynamizer() -> bool:
    """Return True if the current session user has the 'Dynamizer' role."""
    user = frappe.session.user
    try:
        roles = set(frappe.get_roles(user))
        return "Dynamizer" in roles and not "System Manager" in roles
    except Exception:
        # Be safe: if roles cannot be determined, assume not a Dynamizer
        return False


