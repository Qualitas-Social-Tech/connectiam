import frappe
import json
from frappe import request
from datetime import datetime, timedelta
from frappe.utils import getdate, get_datetime, get_url
from itertools import starmap
from frappe import _
from frappe import translate

@frappe.whitelist(methods=["GET"])
def get_beneficiaries():
    # gets the language from the cookie/Accept-Language header
    translate.get_language()

    # Get the current logged in user
    frappe_user_id = frappe.session.user

    # Find communities where the current user is listed as a referent
    user_community_names = frappe.get_all(
        'Child Referent - Community',
        filters={'user': frappe_user_id, 'parenttype': 'Community'},
        pluck='parent'
    ) or []

    beneficiaries = []
    beneficiary_communities_map = {}
    if user_community_names:
        # Find beneficiary names across those communities (deduplicated)
        beneficiary_names = frappe.get_all(
            'Child Beneficiary - Community',
            filters={'parenttype': 'Community', 'parent': ['in', user_community_names]},
            pluck='beneficiary'
        ) or []

        unique_beneficiary_names = list({name for name in beneficiary_names if name})

        if unique_beneficiary_names:
            # Map each beneficiary to all communities they belong to
            b2c_rows = frappe.get_all(
                'Child Beneficiary - Community',
                filters={'parenttype': 'Community', 'beneficiary': ['in', unique_beneficiary_names]},
                fields=['beneficiary', 'parent']
            ) or []

            for row in b2c_rows:
                bname = row.get('beneficiary') if isinstance(row, dict) else getattr(row, 'beneficiary', None)
                cname = row.get('parent') if isinstance(row, dict) else getattr(row, 'parent', None)
                if not bname or not cname:
                    continue
                existing = beneficiary_communities_map.get(bname)
                if not existing:
                    beneficiary_communities_map[bname] = {cname}
                else:
                    existing.add(cname)

            beneficiaries = frappe.get_list(
                'Beneficiary',
                filters={'name': ['in', unique_beneficiary_names]},
                fields=['*']
            )
    
    cleaned_beneficiaries = []
    for beneficiary in beneficiaries:
        # Resolve municipi names for each beneficiary
        if beneficiary.municipality:
            municipi_doc = frappe.get_doc('Municipality', beneficiary.municipality)
            beneficiary.municipality = {
                "municipi_name": municipi_doc.name, 
                "municipality_display_name": _(municipi_doc.municipi_nom)
            }

        # Clean up marital status formatting
        if beneficiary.marital_status:
            display_name = _(beneficiary.marital_status).split(" - ")[1].strip()

            beneficiary.marital_status = {
                "marital_status_name": beneficiary.marital_status,
                "marital_status_display_name": display_name
            }

        # Clean up level of education formatting
        if beneficiary.level_of_education:
            display_name = _(beneficiary.level_of_education).split(" - ")[1].strip()
            beneficiary.level_of_education = {
                "level_of_education_name": beneficiary.level_of_education,
                "level_of_education_display_name": display_name
            }

        # Get hobbies for each beneficiary
        hobbies = frappe.get_all('Child Hobby',
            filters={'parent': beneficiary.name},
            fields=['hobby']
        )

        # Get difficulties in accessing community environments
        difficulties = frappe.get_all('Child Community Access Challenge',
            filters={'parent': beneficiary.name},
            fields=['access_challenge']
        )
        
        # Convert list of difficulty dicts to list of difficulty names
        beneficiary.difficulties_in_accessing_community_environments = [_(d.access_challenge) for d in difficulties]

        
        # Convert list of hobby dicts to list of hobby names
        beneficiary.hobbies = [_(h.hobby) for h in hobbies]
        
        beneficiary.doctype = "Beneficiary"
        beneficiary.image_url = None
        # Get the beneficiary's Frappe user image if available
        if beneficiary.frappe_user:
            # Get the user document using the frappe_user field
            raven_user_doc = frappe.get_doc("Raven User", beneficiary.frappe_user)
            if raven_user_doc and raven_user_doc.user_image:
                # Add the user image URL to the beneficiary object
                base_url = get_url().split(':8000')[0]
                beneficiary.image_url = raven_user_doc.user_image
                
           
        # Clean up output object to only include relevant fields
        cleaned_beneficiary = {
            "doctype": beneficiary.doctype,
            "name": beneficiary.name,
            "nickname": beneficiary.nickname,
            "gender":_(beneficiary.gender),
            "gender_name":beneficiary.gender,
            "dob": beneficiary.dob,
            "marital_status": _(beneficiary.marital_status),
            "level_of_education":_(beneficiary.level_of_education),
            "image": beneficiary.image,
            "id_document_type": beneficiary.id_document_type,
            "id_document_number": beneficiary.id_document_number,
            "lives_alone": _(beneficiary.lives_alone),
            "has_a_smart_device": _(beneficiary.has_a_smart_device),
            "mobile": beneficiary.mobile,
            "phone": beneficiary.phone,
            "derivation": _(beneficiary.derivation),
            "email": beneficiary.email,
            "difficulties_in_accessing_community_environments": beneficiary.difficulties_in_accessing_community_environments,
            "address_line1": beneficiary.address_line1,
            "address_line2": beneficiary.address_line2,
            "zip_code": beneficiary.zip_code,
            "municipality": beneficiary.municipality,
            "country": _(beneficiary.country),
            "observations": beneficiary.observations,
            "contacts_table": beneficiary.contacts_table,
            "hobbies": beneficiary.hobbies,
            "user_verification_code": beneficiary.user_verification_code,
            "image_url": beneficiary.image_url,
            "frappe_user": beneficiary.frappe_user,
            "communities": sorted(list(beneficiary_communities_map.get(beneficiary.name, set())))
        }
        cleaned_beneficiaries.append(cleaned_beneficiary)

    return cleaned_beneficiaries