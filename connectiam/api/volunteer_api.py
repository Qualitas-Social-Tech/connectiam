import frappe
import json
from frappe import request
from datetime import datetime, timedelta
from frappe.utils import getdate, get_datetime, get_url
from itertools import starmap
from frappe import _
from frappe import translate

@frappe.whitelist(methods=["GET"])
def get_volunteers():
  
    # gets the language from the cookie/Accept-Language header
    translate.get_language()
    volunteers = frappe.get_list('Volunteer',
        filters={},
        fields=['*']
    )
    
    # Build a map of frappe_user -> set(community_name) where the user is a referent
    user_ids = [v.frappe_user for v in volunteers if getattr(v, 'frappe_user', None)]
    user_to_communities = {}
    if user_ids:
        rows = frappe.get_all(
            'Child Referent - Community',
            filters={'parenttype': 'Community', 'user': ['in', user_ids]},
            fields=['user', 'parent']
        ) or []
        for row in rows:
            uid = row.get('user') if isinstance(row, dict) else getattr(row, 'user', None)
            cname = row.get('parent') if isinstance(row, dict) else getattr(row, 'parent', None)
            if not uid or not cname:
                continue
            existing = user_to_communities.get(uid)
            if not existing:
                user_to_communities[uid] = {cname}
            else:
                existing.add(cname)
    
    # Resolve municipi names for each item
    for volunteer in volunteers:
        if volunteer.municipality:
            municipi_doc = frappe.get_doc('Municipality', volunteer.municipality)
            volunteer.municipality = {"municipi_name":municipi_doc.name, "municipality_display_name":municipi_doc.municipi_nom}

        # Fetch hobbies, expertise_areas, and skills
        hobbies = frappe.get_all('Child Hobby', filters={'parent': volunteer.name}, fields=['hobby'])
        expertise_areas = frappe.get_all('Child Expertise', filters={'parent': volunteer.name}, fields=['expertise'])
        skills = frappe.get_all('Child Skill', filters={'parent': volunteer.name}, fields=['skill'])
        
        # Convert lists of dicts to lists of strings
        volunteer.hobbies = [_(h.hobby) for h in hobbies]
        volunteer.expertise_areas = [_(e.expertise) for e in expertise_areas] 
        volunteer.skills = [_(s.skill) for s in skills]

        volunteer.gender_name = volunteer.gender
        volunteer.gender = _(volunteer.gender)
        volunteer.doctype = "Volunteer"

        volunteer.image_url = volunteer.image
        
        # Communities where this volunteer is a referent (from Community.referents grid)
        volunteer.communities = sorted(list(user_to_communities.get(getattr(volunteer, 'frappe_user', None), set())))
        
    return volunteers