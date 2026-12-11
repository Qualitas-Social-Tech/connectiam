import frappe


@frappe.whitelist()
def get_context(context):
	"""Get page context for calendar view"""
	context.no_cache = 1
	context.show_sidebar = True 