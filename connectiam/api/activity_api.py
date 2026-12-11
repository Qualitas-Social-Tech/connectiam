import frappe
import hmac
import hashlib
import json
from datetime import timedelta, datetime, date, time
from frappe.utils import getdate, get_datetime
from frappe import request
from frappe import _
from frappe import translate
from frappe.utils import get_url, get_datetime
import random


def _is_truthy(value):
    return True if value in (1, True, "1", "true", "True") else False


def _last_day_of_month(year: int, month: int) -> int:
    if month == 12:
        next_month = datetime(year + 1, 1, 1)
    else:
        next_month = datetime(year, month + 1, 1)
    return (next_month - timedelta(days=1)).day


def _add_months_keep_day(dt: datetime, months: int) -> datetime:
    total_month = dt.month - 1 + months
    year = dt.year + total_month // 12
    month = total_month % 12 + 1
    day = min(dt.day, _last_day_of_month(year, month))
    return datetime(year, month, day, dt.hour, dt.minute, dt.second, dt.microsecond)


def _months_between_floor(start_dt: datetime, end_dt: datetime) -> int:
    # Returns n such that add_months(start, n) <= end < add_months(start, n+1)
    months = (end_dt.year - start_dt.year) * 12 + (end_dt.month - start_dt.month)
    candidate = _add_months_keep_day(start_dt, months)
    if candidate > end_dt:
        months -= 1
    return max(0, months)


def _get_selected_weekdays(activity) -> list:
    # Monday is 0 ... Sunday is 6
    mapping = [
        ("monday", 0),
        ("tuesday", 1),
        ("wednesday", 2),
        ("thursday", 3),
        ("friday", 4),
        ("saturday", 5),
        ("sunday", 6),
    ]
    selected = []
    for field, idx in mapping:
        try:
            if _is_truthy(getattr(activity, field)):
                selected.append(idx)
        except Exception:
            pass
    return selected


def _get_duration(activity) -> timedelta:
    try:
        start_dt = get_datetime(activity.activity_start) if activity.activity_start else None
        end_dt = get_datetime(activity.activity_end) if activity.activity_end else None
        if start_dt and end_dt and end_dt >= start_dt:
            return end_dt - start_dt
    except Exception:
        pass
    return timedelta(0)


def _combine(date_obj: date, time_obj: time) -> datetime:
    return datetime(date_obj.year, date_obj.month, date_obj.day, time_obj.hour, time_obj.minute, time_obj.second, time_obj.microsecond)



def _compute_next_occurrence(activity, now_dt: datetime):
    # Returns (next_start_dt, next_end_dt) or (None, None)
    start_dt = get_datetime(activity.activity_start) if activity.activity_start else None
    end_dt = get_datetime(activity.activity_end) if activity.activity_end else None
    if not start_dt or not end_dt:
        return (None, None)

    duration = end_dt - start_dt
    repeat = _is_truthy(getattr(activity, "repeat_activity", 0))
    if not repeat:
        return (start_dt, end_dt) if start_dt >= now_dt else (None, None)

    freq = getattr(activity, "repeat__on", None) or ""
    repeat_till = getdate(activity.repeat_till) if getattr(activity, "repeat_till", None) else None

    # Helper to validate against repeat_till
    def within_repeat_till(candidate_start: datetime) -> bool:
        if not repeat_till:
            return True
        return candidate_start.date() <= repeat_till

    # If the original start is in the future, the next is the original start
    if start_dt >= now_dt:
        return (start_dt, end_dt) if within_repeat_till(start_dt) else (None, None)

    base_time = start_dt.time()

    if freq == "Daily":
        days_since = (now_dt.date() - start_dt.date()).days
        candidate = start_dt + timedelta(days=days_since)
        if candidate < now_dt:
            candidate += timedelta(days=1)
        if within_repeat_till(candidate):
            return (candidate, candidate + duration)
        return (None, None)

    if freq == "Weekly":
        selected = _get_selected_weekdays(activity)
        if not selected:
            selected = [start_dt.weekday()]
        current_date = now_dt.date()
        for i in range(8):
            d = current_date + timedelta(days=i)
            if d.weekday() in selected:
                candidate = _combine(d, base_time)
                if candidate < now_dt:
                    continue
                if within_repeat_till(candidate):
                    return (candidate, candidate + duration)
        return (None, None)

    # Monthly / Trimestral / Yearly
    step = 1
    if freq == "Trimestral":
        step = 3
    elif freq == "Yearly":
        step = 12
    elif freq == "Monthly":
        step = 1
    else:
        # Unknown frequency -> no next occurrence
        return (None, None)

    months = _months_between_floor(start_dt, now_dt)
    months = (months + (step - 1)) // step * step  # ceil to multiple of step
    candidate = _add_months_keep_day(start_dt, months)
    while candidate < now_dt:
        months += step
        candidate = _add_months_keep_day(start_dt, months)
        # Safety cap
        if months > 2400:  # 200 years
            break
    if candidate >= now_dt and within_repeat_till(candidate):
        return (candidate, candidate + duration)
    return (None, None)


def _compute_last_occurrence_end(activity):
    # Returns last_end_dt for filtering, or None if indefinite future
    start_dt = get_datetime(activity.activity_start) if activity.activity_start else None
    end_dt = get_datetime(activity.activity_end) if activity.activity_end else None
    if not start_dt or not end_dt:
        return None
    duration = end_dt - start_dt
    repeat = _is_truthy(getattr(activity, "repeat_activity", 0))
    if not repeat:
        return end_dt

    repeat_till = getdate(activity.repeat_till) if getattr(activity, "repeat_till", None) else None
    if not repeat_till:
        return None  # indefinite

    freq = getattr(activity, "repeat__on", None) or ""
    horizon = _combine(repeat_till, start_dt.time())

    if freq == "Daily":
        if horizon < start_dt:
            return end_dt
        days = (horizon.date() - start_dt.date()).days
        last_start = start_dt + timedelta(days=days)
        return last_start + duration

    if freq == "Weekly":
        selected = _get_selected_weekdays(activity)
        if not selected:
            selected = [start_dt.weekday()]
        d = horizon.date()
        for i in range(8):
            cand_date = d - timedelta(days=i)
            if cand_date.weekday() in selected:
                last_start = _combine(cand_date, start_dt.time())
                if last_start < start_dt:
                    return end_dt
                return last_start + duration
        return end_dt

    # Monthly / Trimestral / Yearly
    step = 1
    if freq == "Trimestral":
        step = 3
    elif freq == "Yearly":
        step = 12
    elif freq == "Monthly":
        step = 1
    else:
        return end_dt

    if horizon < start_dt:
        return end_dt
    months = _months_between_floor(start_dt, horizon)
    months = (months // step) * step  # floor to multiple of step
    last_start = _add_months_keep_day(start_dt, months)
    if last_start < start_dt:
        return end_dt
    return last_start + duration


def _compute_last_occurrence_start_end(activity):
    """Return (last_start_dt, last_end_dt) of the schedule, or (None, None)."""
    last_end = _compute_last_occurrence_end(activity)
    if last_end is None:
        return (None, None)
    duration = _get_duration(activity)
    last_start = last_end - duration
    return (last_start, last_end)

@frappe.whitelist(methods=["POST"])
def create_activity():
    """Create a new activity from form submission.
    
    POST Parameters:
        activity_title (str): Title of the activity
        activity_description (str): Description of the activity
        activity_start (str): Start datetime in format "YYYY-MM-DD HH:MM:SS" 
        activity_end (str): End datetime in format "YYYY-MM-DD HH:MM:SS"
        limited_places (bool): Whether activity has limited capacity
        capacity (int, optional): Required if limited_places is True
        community_agent (str): Name of community agent
        hobbies (list): List of hobby names
        activity_notes (str): Additional notes
        address_line1 (str): Address line 1
        municipality (str): Name of municipality
        activity_url (str, optional): Activity URL
    """
    # gets the language from the cookie/Accept-Language header
    translate.get_language()

    try:
        data = json.loads(request.data)
        
        # Validate required fields
        required_fields = ['activity_title','activity_start','hobbies','municipality']
        
        for field in required_fields:
            if not data.get(field):
                frappe.throw(f"Field {field} is required")
                
        # Validate capacity if limited places
        if data.get('limited_places'):
            if not data.get('capacity'):
                frappe.throw("Capacity is required when limited places is enabled")
            try:
                capacity = int(data['capacity'])
                if capacity < 1:
                    frappe.throw("Capacity must be a positive number")
            except ValueError:
                frappe.throw("Capacity must be a valid number")

     
        # Create activity doc
        activity = frappe.get_doc({
            "doctype": "Activity",
            "activity_title": data['activity_title'],
            "activity_description": data['activity_description'],
            "activity_start": data['activity_start'],
            "activity_end": data['activity_end'],
            "limited_places": data['limited_places'],
            "capacity": data.get('capacity'),
            "community_agent": data['community_agent'],
            "organized_by_user": frappe.session.user,
            "activity_notes": data.get('activity_notes'),
            "address": data['address_line1'],
            "municipality": data['municipality'],
            "activity_url": data.get('activity_url')
        })
        
        # Add hobbies if provided
        if data.get('hobbies'):
            for hobby in data['hobbies']:
                activity.append("hobbies", {"hobby": hobby})
                
        activity.insert()
        
        return {
            "message": "Activity created successfully",
            "activity_id": activity.name
        }
        
    except Exception as e:
        frappe.throw(str(e))


@frappe.whitelist(methods=["GET"])
def get_activity_form_options():
    """Get options for activity form fields including municipalities, activity types,
    community agents and hobbies.
    
    Returns:
        dict: Dictionary containing:
            - municipalities: List of municipality options (name, display_name)
            - community_agents: List of community agents (name, display_name)
            - hobbies: List of hobby options (name, item)
    """

    # gets the language from the cookie/Accept-Language header
    translate.get_language()

    # Get municipalities
    municipalities = frappe.get_all('Municipality',
        fields=['name', 'municipi_nom']
    )
   
    # Get community agents
    community_agents = frappe.get_list('Community Agent',
        fields=['name', 'display_name']
    )

    # Get hobbies
    hobbies = frappe.get_list('Hobby',
        fields=['name', 'item']
    )
    # Add translated hobby names
    hobbies_with_translation = []
    for hobby in hobbies:
        hobbies_with_translation.append({
            'name': hobby.name,
            'item': _(hobby.item)
        })
    hobbies = hobbies_with_translation

    return {
        'municipalities': municipalities,
        'community_agents': community_agents,
        'hobbies': hobbies
    }

@frappe.whitelist(methods=["GET"])
def get_candidate_activities_for_beneficiary():
    """Get a list of candidate activities for a specific beneficiary.
    
    GET Parameters:
        beneficiary_id (str): Required. The beneficiary ID to find matching activities for.
        
    Returns:
        list: List of activity dictionaries containing matching activities that:
            - Are in the same municipality as the beneficiary
            - Have not expired
            - Have available capacity (if capacity is limited)
    """
    # gets the language from the cookie/Accept-Language header
    translate.get_language()
    
    beneficiary_id = frappe.request.args.get('beneficiary_id')
    if not beneficiary_id:
        frappe.throw("beneficiary_id parameter is required")
        
    # Get beneficiary's municipality
    if not frappe.db.exists('Beneficiary', beneficiary_id):
        frappe.throw(f"Beneficiary {beneficiary_id} not found")
        
    beneficiary = frappe.get_doc('Beneficiary', beneficiary_id)

    # If beneficiary has no municipality, get all activities since we can't filter by municipality
    filters = {}
    if beneficiary.municipality:
        filters['municipality'] = beneficiary.municipality
        
    # Get current datetime for comparison
    now = get_datetime()
    
    # Get all activities in beneficiary's municipality
    activities = frappe.get_list('Activity',
        filters={
            #'municipality': beneficiary.municipality,
        },
        fields=['*']
    )
    
    matching_activities = []


    for activity in activities:
        # Skip if activity end date has passed
        if (activity.activity_end and get_datetime(activity.activity_end) < now) or get_datetime(activity.activity_start) < now:   
           continue
            
        if activity.archived_in_raven:
            continue

        # Check capacity if limited
        if activity.limited_places:
            # Get count of accepted participants
            participant_count = frappe.db.count('Beneficiary_Activity', 
                filters={
                    'activity': activity.name,
                    'status': 'Accepted'
                })
                
            if participant_count >= activity.capacity:
                continue

        # Get number of accepted participants 
        qty_accepted_participants = frappe.db.count('Beneficiary_Activity', 
            filters={
                'activity': activity.name,
                'status': 'Accepted'
            }
        )
        activity.qty_accepted_participants = qty_accepted_participants
            
        # Check if beneficiary already participates in this activity
        already_participates = frappe.db.exists({
            'doctype': 'Beneficiary_Activity',
            'activity': activity.name,
            'beneficiary': beneficiary.name
        })
        
        if already_participates:
            continue


        # Activity matches criteria - enrich with additional data

        # Handle image path
        if activity.image:
            # Ensure the image URL is properly formed with the base URL
            base_url = get_url().split(':8000')[0]
            activity.image_url = activity.image

        # Clean activity to only include essential fields
        cleaned_activity = {
            'name': activity.name,
            'activity_title': activity.activity_title,
            'activity_description': activity.activity_description,
            'activity_start': activity.activity_start,
            'activity_end': activity.activity_end,
            'address': activity.address,
            'municipality': activity.municipality,
            'activity_notes': activity.activity_notes,
            'activity_url': activity.activity_url,
            'limited_places': activity.limited_places,
            'capacity': activity.capacity,
            'qty_accepted_participants': qty_accepted_participants,
            'doctype': "Activity",
            'image_url': activity.image_url
        }
        
        activity = cleaned_activity
        if activity["municipality"]:
            if frappe.db.exists('Municipality', activity["municipality"]):
                municipi_doc = frappe.get_doc('Municipality', activity["municipality"])
                activity["municipality"]= {
                    "municipi_name": municipi_doc.name,
                    "municipality_display_name": municipi_doc.municipi_nom
                }
                
        # Get hobbies
        hobbies = frappe.get_all('Child Hobby',
            filters={'parent': activity["name"]},
            fields=['hobby']
        )
        hobby_ids = [h.hobby for h in hobbies]
        activity_hobbies_items = []
        if hobby_ids:
            parent_hobbies = frappe.get_all('Hobby',
                filters={'name': ['in', hobby_ids]},
                fields=['name', 'item']
            )
            name_to_item = {ph.name: ph.item for ph in parent_hobbies}
            activity_hobbies_items = [_(name_to_item.get(hobby_id, hobby_id)) for hobby_id in hobby_ids]
        activity["hobbies"] = activity_hobbies_items

        # Add to matching activities
        matching_activities.append(activity)
        
    return matching_activities


@frappe.whitelist(methods=["GET"])
def get_activities():
    """Get a list of activities with enriched data.
    
    Returns:
        list: List of activity dictionaries containing:
            - All fields from Activity doctype
            - municipality (dict): Contains municipi_name and municipality_display_name
            - hobbies (list): List of hobby names associated with the activit
            - community_agent (dict): Contains community_agent_name and community_agent_display_name
            - doctype (str): Always "activity"
            - qty_accepted_participants (int): Count of accepted/joined/prescribed participants for this activity
            - is_organizer (bool): True if current user matches `organized_by_user`
    """
    
    # gets the language from the cookie/Accept-Language header
    translate.get_language()

    activities = frappe.get_list('Activity', filters={}, fields=['*'])
    
    # Pre-filter: remove activities whose last possible end was > 15 days ago
    now_dt = get_datetime()
    cutoff_dt = now_dt - timedelta(days=15)
    filtered = []

    for activity in activities:
        last_end = _compute_last_occurrence_end(activity)
        if last_end is not None and last_end < cutoff_dt:
            continue
        
        # Keep last_end for deterministic sorting of recent past items
        setattr(activity, "_last_end_dt", last_end)
        # Compute next appointment for sorting and optional override
        next_start, next_end = _compute_next_occurrence(activity, now_dt)
        setattr(activity, "_next_start_dt", next_start)
        setattr(activity, "_next_end_dt", next_end)
        # For repeating activities with a next instance, override returned start/end
        if next_start is not None and _is_truthy(getattr(activity, "repeat_activity", 0)):
            activity.activity_start = next_start
            activity.activity_end = next_end
        # If repeating but no upcoming instance and still within the cutoff window,
        # display the last occurrence instead of the original values
        elif next_start is None and _is_truthy(getattr(activity, "repeat_activity", 0)):
            last_start_dt, last_end_dt = _compute_last_occurrence_start_end(activity)
            if last_start_dt is not None:
                activity.activity_start = last_start_dt
                activity.activity_end = last_end_dt
        filtered.append(activity)

    def _sort_key(a):
        try:
            start_dt = get_datetime(a.activity_start) if getattr(a, "activity_start", None) else None
        except Exception:
            start_dt = None
        if start_dt is None:
            return (2, float("inf"))
        # Upcoming first by soonest start
        if start_dt >= now_dt:
            return (0, start_dt)
        # Past (within 15 days due to pre-filter) by proximity to now (most recent first)
        proximity_sec = abs((now_dt - start_dt).total_seconds())
        return (1, proximity_sec)

    filtered.sort(key=_sort_key)
    activities = filtered

    for activity in activities:
        # Get hobbies 
        hobbies = frappe.get_all('Child Hobby',
            filters={'parent': activity.name, 'parenttype': 'Activity'},
            fields=['hobby']
        )
        # Convert hobby IDs to translated Hobby.item labels
        hobby_ids = [h.hobby for h in hobbies]
        translated_hobby_items = []
        if hobby_ids:
            parent_hobbies = frappe.get_list('Hobby',
                filters={'name': ['in', hobby_ids]},
                fields=['item']
            )
            # Translate hobby items
            hobbies =[]
            for hobby in parent_hobbies:
                hobbies.append(_(hobby.item))
            
        activity.hobbies = hobbies
        activity.is_owner = False
        activity.is_organizer = False

        # Get blueprint type from the activity's blueprint
        if activity.created_from_blueprint and frappe.db.exists('Activity Blueprint', activity.created_from_blueprint):
            blueprint_type = frappe.get_value('Activity Blueprint', activity.created_from_blueprint, 'blueprint_type')
            activity.blueprint_type = blueprint_type

        # Get current logged in user
        user = frappe.session.user
  
        if activity.organized_by_user and frappe.db.exists('User', activity.organized_by_user):
            activity.is_owner = (activity.organized_by_user == user)
            activity.is_organizer = (activity.organized_by_user == user)
            user_nickname = frappe.get_value('User', activity.organized_by_user, 'first_name')
            # todo: This is no longer a volunteer, change json key to user in frontend and here
            activity.volunteer= {"volunteer_name":activity.organized_by_user, "volunteer_nickname":user_nickname }

        # Get the activity address if it is celebrated on the community agent premises
        if activity.community_agents_premises == True or activity.community_agents_premises == 1:
            if activity.community_agent and frappe.db.exists('Community Agent', activity.community_agent):
                activity.address = frappe.get_value('Community Agent', activity.community_agent, 'phys_address')
                activity.municipality = frappe.get_value('Community Agent', activity.community_agent, 'municipality')

        if activity.municipality:
            if frappe.db.exists('Municipality', activity.municipality):
                municipi_doc = frappe.get_doc('Municipality', activity.municipality)
                activity.municipality = {"municipi_name":municipi_doc.name, "municipality_display_name":municipi_doc.municipi_nom}

        if activity.community_agent and frappe.db.exists('Community Agent', activity.community_agent):
            community_agent_display_name = frappe.get_value('Community Agent', activity.community_agent, 'display_name')
            activity.community_agent = {"community_agent_name":activity.community_agent, "community_agent_display_name":community_agent_display_name }
        
        activity.doctype = "Activity"

        # Get number of accepted participants 
        accepted_participants = frappe.db.count('Beneficiary_Activity', 
            filters={
                'activity': activity.name,
                'status': ['in', ['Accepted', 'Joined', 'Prescribed']]
            }
        )
        activity.qty_accepted_participants = accepted_participants

        # Handle image path
        if activity.image:
            activity.image_url = activity.image
    
        collective = None
        # Handle target_audience field to include both name and display name
        if activity.target_audience:
            # Get the collective field from the Target Audience (Collective doctype)
            if frappe.db.exists('Collective', activity.target_audience):
                collective = frappe.get_value('Collective', activity.target_audience, 'collective')
                activity.target_audience = {
                    "target_audience_name": activity.target_audience,
                    "target_audience_display_name": _(collective)
                }
        else:
            activity.target_audience = {
                    "target_audience_name":  None,
                    "target_audience_display_name": _("Everyone")
                }
            
        # Check if current user is a member of the raven_channel
        if activity.raven_channel:
            # Get channel members to check if current user is a member
            channel_members = frappe.get_all('Raven Channel Member',
                filters={'channel_id': activity.raven_channel},
                fields=['user_id']
            )
            
            # Check if current user is in the channel members list
            current_user = frappe.session.user
            is_member = any(member.user_id == current_user for member in channel_members)
            
            if not is_member:
                activity.raven_channel = None

    return activities


@frappe.whitelist(methods=["GET"])
def get_beneficiary_activity_status_options():
    translate.get_language()
    meta = frappe.get_meta("Beneficiary_Activity")
    field = meta.get_field("status")
    if not field or not getattr(field, "options", None):
        return []
    raw_options = [opt.strip() for opt in field.options.split("\n") if opt and opt.strip()]
    return [{"status": opt, "status_translated": _(opt)} for opt in raw_options]


@frappe.whitelist(methods=["GET"])
def get_beneficiary_activity_attendance_status_options():
    translate.get_language()
    meta = frappe.get_meta("Beneficiary_Activity")
    field = meta.get_field("attendance_status")
    if not field or not getattr(field, "options", None):
        return []
    raw_options = [opt.strip() for opt in field.options.split("\n") if opt and opt.strip()]
    return [{"attendance_status": opt, "attendance_status_translated": _(opt)} for opt in raw_options]


## WARNING: this is not the endpoint for updating the activity recommendation when the beneficiary responds the poll
@frappe.whitelist(methods=["POST"])
def update_activity_recommendation():
    """
    Endpoint to update a beneficiary's response to an activity recommendation.
    
    Expected POST data:
    {
        "beneficiary_activity_id": str,  # ID of the Beneficiary_Activity document
        "answer": str                    # "true" for accept, any other value for reject
    }
    
    Returns:
    {
        "status": str,     # "success" or "error"
        "message": str     # Description of the result or error
    }
    """
    # gets the language from the cookie/Accept-Language header
    translate.get_language()

    try:
        # Get request data
        data = json.loads(request.data)
        
        beneficiary_activity_id = data.get('beneficiary_activity_id')
        answer = data.get('answer')
        
        if not beneficiary_activity_id or answer is None:
            return {'status': 'error', 'message': 'Missing required parameters'}
        # Get the beneficiary activity document
        beneficiary_activity = frappe.get_doc('Beneficiary_Activity', beneficiary_activity_id)
        print(f"Beneficiary Activity ID: {beneficiary_activity_id}, Answer: {answer}")

        # Update status based on answer
        new_status = "Accepted" if answer == "true" else "Rejected"

        beneficiary_activity.status = new_status
        beneficiary_activity.save()
        frappe.db.commit()

        # If rejected, notify the recommender via Raven bot (localized to recipient language)
        if new_status == "Rejected":
            try:
                # Prefer the explicit recommender; if empty, fall back to the document owner
                recommended_user = getattr(beneficiary_activity, "recommended_by_user", None) or getattr(beneficiary_activity, "owner", None)
                if recommended_user:
                    # Resolve bot user
                    bot_user = frappe.db.get_single_value("Connectiam Global Settings", "bot_user")
                    if bot_user:
                        # Preserve current user and language
                        current_user = frappe.session.user
                        current_lang = frappe.local.lang

                        # Switch to recommender's language for message translation
                        recommender_lang = frappe.get_cached_value("User", recommended_user, "language")
                        if recommender_lang:
                            frappe.local.lang = recommender_lang

                        # Prepare placeholders
                        beneficiary_nickname = None
                        if getattr(beneficiary_activity, "beneficiary", None) and frappe.db.exists("Beneficiary", beneficiary_activity.beneficiary):
                            beneficiary_nickname = frappe.get_value("Beneficiary", beneficiary_activity.beneficiary, "nickname")
                        activity_title = None
                        if getattr(beneficiary_activity, "activity", None) and frappe.db.exists("Activity", beneficiary_activity.activity):
                            activity_title = frappe.get_value("Activity", beneficiary_activity.activity, "activity_title")

                        b_label = beneficiary_nickname or beneficiary_activity.beneficiary
                        a_label = activity_title or beneficiary_activity.activity

                        # Localized text
                        text = _("The beneficiary {0} rejected your activity recommendation for the activity {1}").format(b_label, a_label)

                        # Send DM via Raven as bot
                        from raven.api.raven_message import send_message
                        from raven.api.raven_channel import create_direct_message_channel

                        frappe.set_user(bot_user)
                        channel_result = create_direct_message_channel(recommended_user)
                        channel_id = channel_result if isinstance(channel_result, str) else channel_result.name
                        send_message(channel_id=channel_id, text=text)

                        # Restore user and language
                        frappe.set_user(current_user)
                        frappe.local.lang = current_lang
            except Exception as e:
                frappe.log_error(f"Error notifying recommender about rejection: {str(e)}", "Activity Recommendation Rejection Notify Error")

        return {
            'status': 'success',
            'message': f'Beneficiary activity status updated to {new_status}'
        }

    except Exception as e:
        frappe.log_error(f"Error updating activity recommendation: {str(e)}", "Activity Recommendation Error")
        return {
            'status': 'error',
            'message': f'Error updating activity recommendation: {str(e)}'
        }


@frappe.whitelist(methods=["GET"])
def get_reminders_to_send_for_activities():
    """
    Endpoint to get activities that need reminders sent.
    
    This endpoint checks all accepted Beneficiary_Activity records and determines which ones need reminders:
    - For beneficiaries with smart devices, sends reminder directly to them
    - For beneficiaries without smart devices, sends reminder to their assigned volunteer
    - Only sends reminders within 24 hours of activity start time
    - Only sends one reminder per activity (tracks with reminder_sent_date)
    
    Returns:
    List of reminders to be sent, each containing:
    - Activity details
    - Beneficiary details 
    """
    date_now = get_datetime()
    enrollments = frappe.get_list('Beneficiary_Activity', fields=["*"], filters={'status': 'Accepted'})

    reminders = []
    for enrollment_dict in enrollments:
  
        enrollment_doc = frappe.get_doc('Beneficiary_Activity', enrollment_dict.name)
        # Check if enrollment has required fields
        if not enrollment_doc.beneficiary or not enrollment_doc.activity:
            continue
        # Check if beneficiary and activity documents exist
        if not frappe.db.exists("Beneficiary", enrollment_doc.beneficiary) or not frappe.db.exists("Activity", enrollment_doc.activity):
            continue

        if enrollment_dict.activity:
            # Check if the activity exists before processing
            if not frappe.db.exists("Activity", enrollment_dict.activity):
                continue

            activity = frappe.get_doc("Activity", enrollment_doc.activity).as_dict()
            activity_start_date = activity.activity_start
   
            if activity_start_date and activity_start_date >= date_now:
                beneficiary_doc = frappe.get_doc("Beneficiary", enrollment_doc.beneficiary)
              
                # If beneficiary doesn't have a smart device, send reminder to volunteer instead
                if beneficiary_doc.has_a_smart_device == "Doesn't have a smart device" and beneficiary_doc.volunteer:
                    pass #TODO: Implement this

                elif beneficiary_doc.has_a_smart_device == "Has a smart device":
                   pass #TODO: Implement this
                
                if not None: # didn't find anyone to send the message to
                    continue
                
                if not enrollment_doc.reminder_sent_date:
                    # Check if within 24 hours of activity start
                    time_until_start = activity_start_date - date_now
                    if time_until_start <= timedelta(hours=24):
                        # Save reminder sent date
                        enrollment_doc.reminder_sent_date = date_now
                        enrollment_doc.save()
                        frappe.db.commit()

                        # Add reminder
                        reminders.append({
                            "activity": activity,
                            "has_phone": beneficiary_doc.has_a_smart_device == "Has a smart device",
                            "beneficiary": beneficiary_doc
                        })
    return {"reminders": reminders}


def matches_interests(beneficiary, activity):
    '''
    Returns wether the argument beneficiary and activity have matching interests categories
    '''

    filters = {
            'parent': ['=', beneficiary.name],
    }

    beneficiary_hobbies = frappe.get_list("Child Hobby",fields =["*"], filters = filters)

    filters = {
            'parent': ['=', activity.name],
    }

    activity_hobbies = frappe.get_list("Child Hobby",fields =["*"], filters = filters)

    # sort for more efficient matching
    beneficiary_hobbies.sort(key=lambda x: x.categoria, reverse=True)
    activity_hobbies.sort(key=lambda x: x.categoria, reverse=True)

    match = None

    for interest in beneficiary_hobbies:
        match = any (obj.categoria == interest.categoria for obj in activity_hobbies)
        if match:
            return True

    return False

@frappe.whitelist(methods=["DELETE"])
def delete_activity():
    """Delete an activity by its ID.
    
    DELETE Parameters:
        activity_id (str): Required. The ID of the activity to delete.
        
    Returns:
        dict: Message indicating success or error
    """
    try:
        activity_id = frappe.request.args.get('activity_id')
        if not activity_id:
            frappe.throw("activity_id parameter is required")
            
        if not frappe.db.exists('Activity', activity_id):
            frappe.throw(f"Activity {activity_id} not found")
            
        # Delete the activity
        frappe.delete_doc('Activity', activity_id)
        frappe.db.commit()
        
        return {
            "status": "success",
            "message": "Activity deleted successfully"
        }
        
    except Exception as e:
        frappe.throw(str(e))


@frappe.whitelist(methods=["POST"])
def join_activity():
    """Join an activity as a beneficiary resolved by the given frappe user id.
    
    POST body JSON:
        - activity_id (str): Required. Activity to join
        - frappe_user_id (str): Required. User id linked to the Beneficiary (field `frappe_user`)
    
    Behavior:
        - If a Beneficiary_Activity does not exist for (beneficiary, activity), create it with status "Joined".
        - If it exists, update status to "Joined" only if current status is not one of
          ["Accepted", "Prescribed", "Joined"]. If it is, return a translated short error.
    
    Returns JSON:
        { "status": "success"|"error", "message": str, "beneficiary_activity_id": str | None }
    """
    # Ensure translations are set based on Accept-Language/cookie
    translate.get_language()

    try:
        data = json.loads(request.data or '{}')
        activity_id = data.get('activity_id')
        frappe_user_id = data.get('frappe_user_id')

        if not activity_id or not frappe_user_id:
            return {"status": "error", "message": _("Missing required parameters")}

        # Validate activity exists
        if not frappe.db.exists('Activity', activity_id):
            return {"status": "error", "message": _("Activity not found")}

        # Resolve beneficiary from user
        beneficiary_id = frappe.db.get_value('Beneficiary', {"frappe_user": frappe_user_id}, 'name')
        if not beneficiary_id:
            return {"status": "error", "message": _("Beneficiary not found")}

        # Check if Beneficiary_Activity already exists for this combo
        existing_name = frappe.db.exists({
            'doctype': 'Beneficiary_Activity',
            'beneficiary': beneficiary_id,
            'activity': activity_id
        })

        terminal_statuses = {"Accepted", "Prescribed", "Joined"}

        if existing_name:
            ba = frappe.get_doc('Beneficiary_Activity', existing_name)
            current_status = (ba.status or '').strip() or 'Unknown'

            if current_status in terminal_statuses:
                return {
                    "status": "error",
                    "message": _("Already in {0}").format(_(current_status))
                }

            # Update status to Joined
            ba.status = 'Joined'
            ba.save(ignore_permissions=True)
            frappe.db.commit()
            return {
                "status": "success",
                "message": _("Joined"),
                "beneficiary_activity_id": ba.name
            }

        # Create new Beneficiary_Activity with status Joined
        ba = frappe.get_doc({
            'doctype': 'Beneficiary_Activity',
            'beneficiary': beneficiary_id,
            'activity': activity_id,
            'status': 'Joined'
        })
        ba.insert(ignore_permissions=True)
        frappe.db.commit()
        return {
            "status": "success",
            "message": _("Joined"),
            "beneficiary_activity_id": ba.name
        }
    except Exception as e:
        frappe.log_error(f"Error joining activity: {str(e)}", "Join Activity Error")
        return {"status": "error", "message": _("Error joining activity")}