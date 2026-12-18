import frappe
from frappe import _
import re



def get_data():
    return {
        "fieldname": "volunteer",
        "transactions": [
            {
                "label": _("Entity-Volunteer Commitment"),
                "items": ["Entity-Volunteer Commitment"]
            },

        ],
    }