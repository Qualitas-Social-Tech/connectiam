import frappe
import json
from frappe import request
from datetime import datetime, timedelta
from frappe.utils import getdate, get_datetime, get_url
from itertools import starmap
from frappe import _
from frappe import translate

@frappe.whitelist(methods=["GET"])
def get_community_agents_detail():
    translate.get_language()
    community_agent_name = frappe.request.args.get('community_agent_name')

    # Check if community agent exists
    if not frappe.db.exists('Community Agent', community_agent_name):
        frappe.throw(_("Community Agent not found"))

    # Get the detail of a comunity agent
    agent = frappe.get_doc('Community Agent', community_agent_name)

    if not agent:
        frappe.throw(_("Community Agent not found"))

    # Get services list
    services = frappe.get_all('Child Service',
        filters={'parent': agent.name},
        fields=['service']
    )
    agent.services_list = [_(s.service) for s in services]

    # Get resources list 
    resources = frappe.get_all('Child Resource',
        filters={'parent': agent.name},
        fields=['resource']
    )
    agent.resources_list = [_(r.resource) for r in resources]

    # Get municipality details
    if agent.municipality:
        municipi_doc = frappe.get_doc('Municipality', agent.municipality)
        agent.municipality = {
            "municipality_name": municipi_doc.name,
            "municipality_display_name": municipi_doc.municipi_nom
        }

    # Get agent type details
    if agent.agent_type:
        agent_type_doc = frappe.get_doc('Community Agent Type', agent.agent_type)
        agent.agent_type = {
            "type_name": agent_type_doc.name,
            "type_display_name": _(agent_type_doc.type)
        }

    # Handle image path
    if agent.image:
        agent.image_url = agent.image
         
    # Clean up output object
    cleaned_agent = {
        "name": agent.name,
        "display_name": agent.display_name,
        "description": agent.description,
        "email_address": agent.email_address,
        "phone_number": agent.phone_number,
        "phys_address": agent.phys_address,
        "municipality": agent.municipality,
        "postal_code": agent.postal_code,
        "agent_type": agent.agent_type,
        "contribution_type": _(agent.contribution_type),
        "services_list": agent.services_list,
        "resources_list": agent.resources_list,
        "image_url": agent.image_url
    }
    return cleaned_agent


@frappe.whitelist(methods=["GET"])
def get_community_agents():
    # Get all community agents with specified fields
    community_agents = frappe.get_list('Community Agent',
        fields=[
            'name',
            'display_name',
            'municipality',
            'image'
        ]
    )

    cleaned_agents = []
    for agent in community_agents:
        # Get municipality details
        if agent.municipality:
            municipi_doc = frappe.get_doc('Municipality', agent.municipality)
            agent.municipality = {
                "municipality_name": municipi_doc.name,
                "municipality_display_name": municipi_doc.municipi_nom
            }
        # Handle image path
        if agent.image:
            agent.image_url = agent.image
    
        # Clean up output object
        cleaned_agent = {
            "name": agent.name,
            "display_name": agent.display_name,
            "municipality": agent.municipality,
            "image_url": agent.image_url
        }
        cleaned_agents.append(cleaned_agent)

    return cleaned_agents