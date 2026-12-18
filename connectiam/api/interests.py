import frappe
import json
from frappe import request
from datetime import datetime, timedelta
from frappe.utils import getdate, get_datetime
from itertools import starmap
from frappe import _
from frappe import translate

@frappe.whitelist(methods=["GET"])
def get_interests():
    # Get all hobby documents
    interests = frappe.get_all('Hobby', 
        fields=['name', 'item']
    )

    # Format response with translations
    formatted_interests = []
    for interest in interests:
        formatted_interests.append({
            'name': interest.name,
            'display_name': _(interest.item)
        })

    return formatted_interests
