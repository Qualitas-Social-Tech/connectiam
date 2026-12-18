import frappe
from frappe import _
import json
from frappe.utils import get_url, get_datetime
from frappe import translate
from datetime import datetime, timedelta
from connectiam.permissions import get_user_workspace

@frappe.whitelist(methods=["GET"])
def get_activity_blueprints():
    """
    Get all activity blueprints with their linked fields resolved
    """
    # gets the language from the cookie/Accept-Language header
    translate.get_language()
    
    try:
        # Get all activity blueprints
        activity_blueprints = frappe.get_list(
            "Activity Blueprint",
            fields=["*"]
        )

        # Process each blueprint to resolve linked fields and handle image paths
        for blueprint in activity_blueprints:
            # Handle link field: blueprint_type
            if blueprint.get("blueprint_type"):
                # Check if blueprint_type exists before getting doc
                if frappe.db.exists("Activity Blueprint Type", blueprint.get("blueprint_type")):
                    blueprint_type = frappe.get_doc("Activity Blueprint Type", blueprint.get("blueprint_type"))
                    blueprint["blueprint_type"] = {"blueprint_type_name":blueprint_type.name, "blueprint_type_description":_(blueprint_type.blueprint_type)}
                

            # Handle link field: target_audience
            if blueprint.get("target_audience"):
                target_audience = blueprint.get("target_audience")
                # Check if collective exists before getting doc
                if frappe.db.exists("Collective", target_audience):
                    collective = frappe.get_doc("Collective", target_audience)
                    blueprint["target_audience"] = {"target_audience_name":collective.name, "target_audience_description":_(collective.collective)} 
            else:
                blueprint["target_audience"] = {"target_audience_name": None, "target_audience_description": _("Everyone")}

            # Handle image path
            if blueprint.get("image"):
                # Get the base URL for the Frappe site
                
                # Ensure the image URL is properly formed with the base URL
                base_url = get_url().split(':8000')[0]
                blueprint["image"] = blueprint.get("image")
                blueprint["frappe_image_url"] = blueprint.get("image")

        return {
            "status": "success",
            "message": _("Activity blueprints fetched successfully"),
            "data": activity_blueprints
        }

    except Exception as e:
        frappe.log_error(title=_("Error fetching activity blueprints"), message=str(e))
        return {
            "status": "error",
            "message": _("Could not fetch activity blueprints: {0}").format(str(e))
        }

@frappe.whitelist(methods=["POST"])
def create_activity_from_blueprint():
    """
    Create a new activity from a blueprint template with additional user data
    
    Expected request body:
    {
        "blueprint_id": "ID of the Activity Blueprint",
        "start_datetime": "Start date and time for the activity",
        "duration_minutes": "Duration of the activity in minutes (integer)",
        "beneficiaries": ["List of Beneficiary names to recommend the activity to"],
        "community_agent": "Name of the Community Agent",
        "is_limited_places": true/false,
        "num_places": Number of available places (if limited),
        "description": "Description of the activity",
        "title": "Title of the activity",
        "hobbies": ["List of hobbies"],
        "movie_or_play": "Movie or Play text",
        "starting_point: "Hike starting point",
        "destination_point": "Hike destination point",
        "cost": "Cost of the activity",
        "municipality": "Name of the municipality"
     }
    """
    try:
        # Get request data
        request_data = frappe.local.form_dict
        
        # Validate required fields - removed municipality from required fields
        required_fields = ["blueprint_id", "start_datetime", "beneficiaries", "community_agent"]
        for field in required_fields:
            if field not in request_data:
                frappe.throw(_("Missing required field: {0}").format(field))
        
        # Extract data from request
        blueprint_id = request_data.get("blueprint_id")
        start_datetime = request_data.get("start_datetime")
        # Optional duration in MINUTES; if provided, overrides blueprint duration when computing end time
        duration_minutes = request_data.get("duration_minutes")
        beneficiaries = request_data.get("beneficiaries")
        community_agent = request_data.get("community_agent")

        is_limited_places = request_data.get("is_limited_places", 0)
        num_places = request_data.get("num_places", 0)
        description = request_data.get("description", "")
        title = request_data.get("title", "")
        hobbies = request_data.get("hobbies", [])
        movie_or_play = request_data.get("movie_or_play", "")
        starting_point = request_data.get("starting_point", "")
        destination_point = request_data.get("destination_point", "")
        cost = request_data.get("cost", 0)
        municipality = request_data.get("municipality", "")

        # Get user workspace
        user_workspace = get_user_workspace(frappe.session.user)
        
        # Convert is_limited_places to int/bool if it's a string
        if isinstance(is_limited_places, str):
            is_limited_places = is_limited_places.lower() in ["1", "true", "yes"]
        
        # Convert num_places to int if it's a string
        if isinstance(num_places, str) and num_places.isdigit():
            num_places = int(num_places)
        
        # Convert beneficiaries to list if it's a string
        if isinstance(beneficiaries, str):
            try:
                beneficiaries = json.loads(beneficiaries)
            except:
                frappe.throw(_("Beneficiaries must be a valid JSON array"))

        # Normalize duration_minutes to an int if provided
        if duration_minutes is not None:
            if isinstance(duration_minutes, str):
                if duration_minutes.isdigit() or (duration_minutes.startswith("-") and duration_minutes[1:].isdigit()):
                    duration_minutes = int(duration_minutes)
                else:
                    frappe.throw(_("Duration must be an integer number of minutes"))
            elif isinstance(duration_minutes, (int,)):
                # already an int
                pass
            else:
                frappe.throw(_("Duration must be an integer number of minutes"))
            if duration_minutes < 0:
                frappe.throw(_("Duration cannot be negative"))
        
        # Validate blueprint exists
        if not frappe.db.exists("Activity Blueprint", blueprint_id):
            frappe.throw(_("Activity Blueprint {0} not found").format(blueprint_id))
            
        # Get blueprint
        blueprint = frappe.get_doc("Activity Blueprint", blueprint_id)
        
        if community_agent and not frappe.db.exists("Community Agent", community_agent):
            frappe.throw(_("Community Agent {0} not found").format(community_agent))

        if not municipality and community_agent:
            ca_doc = frappe.get_doc("Community Agent", community_agent)
            municipality = ca_doc.municipality
        
        if not municipality:
            frappe.throw(_("Community Agent {0} does not have a municipality assigned").format(community_agent))
        
        # Calculate end datetime using provided duration (minutes) or fallback to blueprint duration (seconds)
        activity_end = None
        blueprint_duration = blueprint.approx_duration
        if start_datetime:
            try:
                start_dt = get_datetime(start_datetime)
                if duration_minutes is not None:
                    end_dt = start_dt + timedelta(minutes=duration_minutes)
                    activity_end = end_dt
                elif blueprint_duration:
                    end_dt = start_dt + timedelta(seconds=blueprint_duration)
                    activity_end = end_dt
            except Exception as e:
                frappe.log_error(f"Error calculating end datetime: {str(e)}")
                # If calculation fails, don't set end_datetime

        # Check if blueprint is of type walk and set community_agents_premises accordingly
        community_agents_premises_value = True

        if blueprint.blueprint_type == "Walk":
            community_agents_premises_value = False

        # Create activity after all validations pass
        activity = frappe.get_doc({
            "doctype": "Activity",
            "activity_title": title,
            "activity_description": description,
            "image": blueprint.image,
            "created_from_blueprint": blueprint_id,
            "organized_by_user": frappe.session.user,
            "community_agent": community_agent or None,
            "community_agents_premises": community_agents_premises_value,
            "target_audience": blueprint.target_audience,
            "activity_start": start_datetime,
            "activity_end": activity_end,
            "municipality": municipality,
            "workspace": user_workspace,
            "limited_places": is_limited_places,
            "capacity": num_places if is_limited_places else 0,
            "movie_or_play": movie_or_play or None,
            "starting_point": starting_point or None,
            "destination_point": destination_point or None,
            "cost": cost
        })
        
         # Add hobbies if provided
        if hobbies:
            for hobby in hobbies:
                activity.append("hobbies", {"hobby": hobby})
   
        # Save the activity
        activity.insert()
        frappe.db.commit()
        
        # Add beneficiaries
        for beneficiary in beneficiaries:
            # Validate beneficiary exists
            if not frappe.db.exists("Beneficiary", beneficiary):
                continue
                
            # Create activity recommendation
            recommendation = frappe.get_doc({
                "doctype": "Beneficiary_Activity",
                "activity": activity.name,
                "beneficiary": beneficiary,
                "status": "Recommended"
            })
            
        
            recommendation.insert()

        frappe.db.commit()
        return {
            "status": "success",
            "message": _("Activity created successfully"),
            "data": {
                "activity": activity.name
            }
        }
        
    except Exception as e:
        frappe.log_error(title=_("Error creating activity from blueprint"), message=str(e))
        return {
            "status": "error",
            "message": _("Could not create activity: {0}").format(str(e))
        }