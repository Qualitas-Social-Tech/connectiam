import frappe
from frappe import _
import re


def get_data():
    transactions = []
    transactions += [
        {
            "label": _("<br>&nbsp;&nbsp;&nbsp;&nbsp;1. Documents"),
            "items": ["Qualitative Interview","Program Deregistration"],
        },
        #{
         #   "label": _("<br>&nbsp;&nbsp;&nbsp;&nbsp;2. Enquestes"),
         #   "items": ["Survey_User"],
        #},
        #{
        #    "label": _("Other"),
        #    "items": [
        #    ],
        #}
    ]

    return {
        "heatmap": True,
            "heatmap_message": _(
            "Based on transactions made on this beneficiary sheet."
            ),
        "fieldname": "beneficiary",
        "transactions": transactions,
    }
