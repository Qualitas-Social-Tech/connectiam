"""API for the beneficiary intake interview (Qualitative Interview).

The questionnaire itself is not hardcoded: the question fields are read from the
Qualitative Interview DocType, so whoever deploys the app can define their own
questions (by editing the DocType or with Customize Form) and these endpoints
serve them without code changes.
"""
import json

import frappe
from frappe import _

DOCTYPE = "Qualitative Interview"
SYSTEM_FIELDS = {"beneficiary", "workspace"}
LAYOUT_FIELDTYPES = {"Section Break", "Column Break", "Tab Break", "HTML", "Button", "Heading", "Fold"}


def _questionnaire_fields():
    """The question fields currently defined on the DocType."""
    return [
        df for df in frappe.get_meta(DOCTYPE).fields
        if df.fieldtype not in LAYOUT_FIELDTYPES
        and df.fieldname not in SYSTEM_FIELDS
        and not df.read_only
        and not df.hidden
    ]


def _beneficiary_from(value):
    if not value:
        frappe.throw(_("A beneficiary is required"))
    frappe.has_permission("Beneficiary", "read", doc=value, throw=True)
    return value


def _serialize(value):
    if isinstance(value, list):
        return [row.as_dict() for row in value]
    return value


@frappe.whitelist(methods=["GET"])
def beneficiary_has_qualitative_interview(beneficiary_id=None):
    beneficiary = _beneficiary_from(beneficiary_id)
    return {"has_qualitative_interview": bool(frappe.db.exists(DOCTYPE, {"beneficiary": beneficiary}))}


@frappe.whitelist(methods=["GET"])
def get_beneficiary_qualitative_interview(beneficiary_id=None):
    """Return the beneficiary's interview answers keyed by fieldname."""
    beneficiary = _beneficiary_from(beneficiary_id)
    name = frappe.db.exists(DOCTYPE, {"beneficiary": beneficiary})
    if not name:
        return {"result": "success", "has_qualitative_interview": False, "answers": {}}

    doc = frappe.get_doc(DOCTYPE, name)
    doc.check_permission("read")
    return {
        "result": "success",
        "has_qualitative_interview": True,
        "qualitative_interview_id": doc.name,
        "answers": {df.fieldname: _serialize(doc.get(df.fieldname)) for df in _questionnaire_fields()},
    }


@frappe.whitelist(methods=["GET"])
def get_qualitative_interview_form_data():
    """Describe the questionnaire so a client can render it."""
    return {
        "fields": [
            {
                "fieldname": df.fieldname,
                "label": _(df.label) if df.label else df.fieldname,
                "fieldtype": df.fieldtype,
                "options": df.options,
                "reqd": df.reqd,
                "description": _(df.description) if df.description else None,
            }
            for df in _questionnaire_fields()
        ]
    }


@frappe.whitelist(methods=["POST"])
def save_qualitative_interview():
    """Create or update a beneficiary's interview.

    JSON body: {"beneficiary_name": "<Beneficiary ID>", "<fieldname>": <value>, ...}
    Only fields that belong to the questionnaire are written.
    """
    data = json.loads(frappe.request.data or "{}")
    beneficiary = _beneficiary_from(data.get("beneficiary_name"))

    name = frappe.db.exists(DOCTYPE, {"beneficiary": beneficiary})
    doc = frappe.get_doc(DOCTYPE, name) if name else frappe.new_doc(DOCTYPE)
    doc.beneficiary = beneficiary
    for df in _questionnaire_fields():
        if df.fieldname in data:
            doc.set(df.fieldname, data[df.fieldname])
    doc.save()

    return {
        "status": "success",
        "message": _("Qualitative interview saved successfully"),
        "qualitative_interview_id": doc.name,
    }
