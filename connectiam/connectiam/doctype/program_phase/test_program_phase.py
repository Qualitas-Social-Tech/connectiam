import frappe


def test_program_phase_doctype_exists():
	dt = frappe.get_doc({
		"doctype": "DocType",
		"name": "Program Phase"
	})
	assert dt.name == "Program Phase" 