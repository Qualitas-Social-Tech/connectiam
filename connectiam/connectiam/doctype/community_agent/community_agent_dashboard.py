import frappe
from frappe import _
import re



def get_data():
    return {
        "fieldname": "community_agent",
        "transactions": [
            {
                "label": _("Community Agent Commitment"),
                "items": ["Community Agent Commitment"]
            },

        ],
    }