import frappe

@frappe.whitelist(allow_guest=True)
def get_gmaps_api_key():
    return frappe.db.get_single_value('Connectiam Global Settings', 'gmaps_api_key')