import frappe
import json


def _get_current_user_workspace(user: str | None = None) -> str | None:
	if not user:
		user = frappe.session.user
	if not user:
		return None
	member = frappe.get_all(
		"Connectiam Workspace Member",
		filters={"user": user},
		fields=["workspace"],
		limit=1,
		ignore_permissions=True,
	)
	return member[0].workspace if member else None


def link_to_workspace(doc, method=None):
	if not doc or not getattr(doc, "dt", None):
		return
	workspace = _get_current_user_workspace()
	if not workspace:
		return

	# Build a client-side expression: prefer boot, then window, then localStorage
	ws_literal = json.dumps(workspace)
	expr = (
		"eval: ("
		"(typeof frappe!== 'undefined' && frappe.boot && frappe.boot.connectiam_workspace) ? frappe.boot.connectiam_workspace : "
		"((typeof window!=='undefined' && window.connectiam_workspace) || (typeof localStorage!=='undefined' && localStorage.getItem('connectiam_workspace')) || '')"
		") == " + ws_literal
	)

	# Ensure not server-mandatory anywhere; always set depends_on, but only set
	# mandatory_depends_on if the CF was created as mandatory
	update_values = {"reqd": 0, "depends_on": expr}
	try:
		if getattr(doc, "reqd", 0):
			update_values["mandatory_depends_on"] = expr
	except Exception:
		pass

	frappe.db.set_value(
		"Custom Field",
		doc.name,
		update_values,
		update_modified=False,
	)

	# Avoid duplicate mapping rows
	existing = frappe.get_all(
		"Workspace Custom Field",
		filters={"custom_field": doc.name},
		pluck="name",
		ignore_permissions=True,
	)
	if not existing:
		frappe.get_doc(
			{
				"doctype": "Workspace Custom Field",
				"workspace": workspace,
				"custom_field": doc.name,
			}
		).insert(ignore_permissions=True)

	# Clear caches so meta re-evaluates depends_on
	frappe.clear_document_cache("Custom Field", doc.name)
	frappe.clear_cache(doctype=doc.dt)


def unlink_from_workspace(doc, method=None):
	if not doc:
		return
	names = frappe.get_all(
		"Workspace Custom Field",
		filters={"custom_field": doc.name},
		pluck="name",
		ignore_permissions=True,
	)
	for name in names:
		frappe.delete_doc("Workspace Custom Field", name, ignore_permissions=True, force=True) 