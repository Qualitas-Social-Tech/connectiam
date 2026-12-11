import frappe
import json
from frappe import request
from datetime import datetime, timedelta
from frappe.utils import getdate, get_datetime, get_url
from itertools import starmap
from frappe import _

@frappe.whitelist(methods=["GET"])
def get_beneficiary_assigned_activities():
    beneficiary_name = frappe.request.args.get('beneficiary_id')
    
    if not beneficiary_name:
        frappe.throw("Beneficiary name is required")
        
    # Get all activities assigned to this beneficiary
    participations = frappe.get_all('Beneficiary_Activity',
        filters={
            'beneficiary': beneficiary_name
        },
        fields=['name', 'activity', 'status']
    )

    activities = []
    for participation in participations:
        if participation.activity:
            activity_doc = None
            if frappe.db.exists('Activity', participation.activity):
                activity_doc = frappe.get_doc('Activity', participation.activity)
            else:
                continue
            
            if activity_doc:
                # Handle image path
                image_url = None
                if activity_doc.image:
                    # Ensure the image URL is properly formed with the base URL
                    base_url = get_url().split(':8000')[0]
                    image_url = activity_doc.image
          
                if activity_doc:
                    activities.append({
                        'activity_id': activity_doc.name,
                        'beneficiary_activity_id': participation.name,
                        'activity_title': activity_doc.activity_title,
                        'status':{
                                    'name': participation.status,
                                    'display_name': _(participation.status)
                                },
                        'image_url': image_url
                    })
    
    return activities



@frappe.whitelist(methods=["GET"])
def get_confirmed_participants():
    activity_name = frappe.request.args.get('activity_id')
    
    if not activity_name:
        frappe.throw("Activity ID is required")
        
    participations = frappe.get_all('Beneficiary_Activity',
        filters={
            'activity': activity_name,
            'status': ['in', ['Prescribed', 'Accepted', 'Joined']]
        },
        fields=['*']
    )

    cleaned_participations = []
    for participation in participations:
        if participation.beneficiary:
            beneficiary_doc = None
            if frappe.db.exists('Beneficiary', participation.beneficiary):
                beneficiary_doc = frappe.get_doc('Beneficiary', participation.beneficiary)
            
            if beneficiary_doc:
                # Get beneficiary's profile image from Raven User if available
                beneficiary_image = None
                if beneficiary_doc.frappe_user:
                    # Check if the frappe_user exists in the Raven User doctype
                    if frappe.db.exists('Raven User', beneficiary_doc.frappe_user):
                        # Get the user_image field from the Raven User
                        user_image = frappe.db.get_value('Raven User', beneficiary_doc.frappe_user, 'user_image')
                        if user_image:
                            beneficiary_image = user_image
                # Create a new cleaned object with only the needed fields
                cleaned_participation = {
                    "name": participation.name,
                    "beneficiary": {
                        "beneficiary_name": beneficiary_doc.name if beneficiary_doc else None,
                        "nickname": beneficiary_doc.nickname if beneficiary_doc else None,
                        "age": (datetime.now().year - getdate(beneficiary_doc.dob).year) if beneficiary_doc and beneficiary_doc.dob else None,
                        "gender": _(beneficiary_doc.gender or None)
                    },
                    "activity": participation.activity,
                    "status": {
                                'name': participation.status,
                                'display_name': _(participation.status)
                            },
                    "attendance_status": participation.attendance_status,
                    "recommendation_date": participation.recommendation_date,
                    "acceptance_date": participation.acceptance_date,
                    "rejection_date": participation.rejection_date,
                    "unregistration_date": participation.unregistration_date,
                    "reminder_sent_date": participation.reminder_sent_date,
                    "image_url": beneficiary_image
                }
                cleaned_participations.append(cleaned_participation)

    return cleaned_participations

@frappe.whitelist(methods=["GET"])
def get_participants():
    activity_name = frappe.request.args.get('activity_id')
    
    if not activity_name:
        frappe.throw("Activity ID is required")
        
    participations = frappe.get_all('Beneficiary_Activity',
        filters={
            'activity': activity_name
        },
        fields=['*']
    )

    cleaned_participations = []
    for participation in participations:
        if participation.beneficiary:
            beneficiary_doc = None
            if frappe.db.exists('Beneficiary', participation.beneficiary):
                beneficiary_doc = frappe.get_doc('Beneficiary', participation.beneficiary)
            
            if beneficiary_doc:
                print(beneficiary_doc.name)
                # Get beneficiary's profile image from Raven User if available
                beneficiary_image = None
                if beneficiary_doc.frappe_user:
                    # Check if the frappe_user exists in the Raven User doctype
                    if frappe.db.exists('Raven User', beneficiary_doc.frappe_user):
                        # Get the user_image field from the Raven User
                        user_image = frappe.db.get_value('Raven User', beneficiary_doc.frappe_user, 'user_image')
                        if user_image:
                            # Ensure the image URL is properly formed with the base URL
                            base_url = get_url().split(':8000')[0]
                            beneficiary_image = user_image
                # Create a new cleaned object with only the needed fields
                cleaned_participation = {
                    "name": participation.name,
                    "beneficiary": {
                        "beneficiary_name": beneficiary_doc.name if beneficiary_doc else None,
                        "nickname": beneficiary_doc.nickname if beneficiary_doc else None,
                        "age": (datetime.now().year - getdate(beneficiary_doc.dob).year) if beneficiary_doc and beneficiary_doc.dob else None,
                        #"municipality":{
                        #    "municipality_name": beneficiary_doc.municipality,
                        #    "municipality_display_name": frappe.get_value('Municipality', beneficiary_doc.municipality, 'municipi_nom') if beneficiary_doc.municipality else None
                        #},
                        "gender": _(beneficiary_doc.gender or None)
                    },
                    "activity": participation.activity,
                    "status": {
                                'name': participation.status,
                                'display_name': _(participation.status)
                            },
                    "attendance_status": participation.attendance_status,
                    "recommendation_date": participation.recommendation_date,
                    "acceptance_date": participation.acceptance_date,
                    "rejection_date": participation.rejection_date,
                    "unregistration_date": participation.unregistration_date,
                    "reminder_sent_date": participation.reminder_sent_date,
                    "image_url": beneficiary_image
                }
                cleaned_participations.append(cleaned_participation)

    return cleaned_participations

@frappe.whitelist(methods=["POST"])
def assign_beneficiaries_to_activity():
    try:
        data = json.loads(frappe.request.data)
        activity_id = data.get('activity_id')
        beneficiary_names = data.get('beneficiary_names', [])
        
        if not activity_id:
            return {"success": False, "message": "Activity ID is required"}
            
        if not beneficiary_names or not isinstance(beneficiary_names, list):
            return {"success": False, "message": "A list of beneficiary names is required"}
            
        # Check if activity exists
        if not frappe.db.exists('Activity', activity_id):
            return {"success": False, "message": f"Activity with ID {activity_id} does not exist"}
            
        results = {
            "success": True,
            "created": [],
            "skipped": []
        }
        
        current_datetime = datetime.now()
        
        for beneficiary_name in beneficiary_names:
            # Check if beneficiary exists
            if not frappe.db.exists('Beneficiary', beneficiary_name):
                results["skipped"].append({
                    "beneficiary": beneficiary_name,
                    "reason": "Beneficiary does not exist"
                })
                continue
                
            # Check if the relationship already exists
            existing = frappe.db.exists('Beneficiary_Activity', {
                'beneficiary': beneficiary_name,
                'activity': activity_id
            })
            
            if existing:
                results["skipped"].append({
                    "beneficiary": beneficiary_name,
                    "reason": "Already assigned to this activity"
                })
                continue
                
            # Create new Beneficiary_Activity record
            new_participation = frappe.get_doc({
                "doctype": "Beneficiary_Activity",
                "beneficiary": beneficiary_name,
                "activity": activity_id,
                "status": "Recommended",
                "recommendation_date": current_datetime
            })
            
            new_participation.insert(ignore_permissions=True)
            frappe.db.commit()
            
            results["created"].append({
                "beneficiary": beneficiary_name,
                "beneficiary_activity_id": new_participation.name
            })
        
        return results
        
    except Exception as e:
        frappe.log_error(f"Error assigning beneficiaries to activity: {str(e)}")
        return {"success": False, "message": str(e)}


@frappe.whitelist(methods=["POST"])
def set_beneficiary_activity_attendance_status():
    """Set the attendance_status for a Beneficiary_Activity document.

    Expected JSON body:
    {
        "beneficiary_activity_id": "BA-0001",  // or "name"
        "attendance_status": "Absent"          // One of: Absent, Attended, Unknown
    }
    """
    try:
        data = json.loads(frappe.request.data)
        beneficiary_activity_id = data.get('beneficiary_activity_id') or data.get('name')
        attendance_status = data.get('attendance_status')

        if not beneficiary_activity_id:
            return {"success": False, "message": "beneficiary_activity_id (or name) is required"}

        if attendance_status is None:
            return {"success": False, "message": "attendance_status is required"}

        # Validate value against DocType field options
        meta = frappe.get_meta('Beneficiary_Activity')
        field = meta.get_field('attendance_status')
        allowed_options = []
        if field and getattr(field, 'options', None):
            allowed_options = [opt.strip() for opt in field.options.split('\n') if opt and opt.strip()]

        if allowed_options and attendance_status not in allowed_options:
            return {
                "success": False,
                "message": f"Invalid attendance_status. Allowed: {', '.join(allowed_options)}"
            }

        if not frappe.db.exists('Beneficiary_Activity', beneficiary_activity_id):
            return {"success": False, "message": f"Beneficiary_Activity {beneficiary_activity_id} not found"}

        doc = frappe.get_doc('Beneficiary_Activity', beneficiary_activity_id)
        doc.attendance_status = attendance_status
        doc.save(ignore_permissions=True)
        frappe.db.commit()

        return {
            "success": True,
            "beneficiary_activity_id": doc.name,
            "attendance_status": doc.attendance_status
        }

    except Exception as e:
        frappe.log_error(f"Error setting attendance_status: {str(e)}")
        return {"success": False, "message": str(e)}