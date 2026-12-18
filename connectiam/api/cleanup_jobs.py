import frappe
import hmac
import hashlib
import json
from datetime import timedelta
from frappe.utils import getdate, get_datetime
from rq import Queue, Retry
import random

def scheduled_cleanup_beneficiary_activity():
    frappe.logger().info("Enqueuing beneficiary activity cleanup")
    frappe.enqueue(
        'connectiam.api.cleanup_jobs.rqjob_cleanup_beneficiary_activity',
        queue='long',
        timeout=300,
        event = 'scheduled_cleanup_beneficiary_activity',
        job_name='connectiam.api.cleanup_jobs.rqjob_cleanup_beneficiary_activity',
    )


def rqjob_cleanup_beneficiary_activity():
    frappe.logger().info("Running rqjob_cleanup_beneficiary_activity")
    
    # Get all Beneficiary_Activity records
    beneficiary_activities = frappe.get_all('Beneficiary_Activity', fields=['name', 'beneficiary', 'activity'])

    for ba in beneficiary_activities:
        should_delete = False
        
        # Check if beneficiary exists
        if not frappe.db.exists('Beneficiary', ba.beneficiary):
            frappe.logger().info(f"Beneficiary {ba.beneficiary} not found for Beneficiary_Activity {ba.name}")
            should_delete = True
            
        # Check if activity exists    
        if not frappe.db.exists('Activity', ba.activity):
            frappe.logger().info(f"Activity {ba.activity} not found for Beneficiary_Activity {ba.name}")
            should_delete = True
            
        if should_delete:
            frappe.delete_doc('Beneficiary_Activity', ba.name)
            frappe.db.commit()
            frappe.logger().info(f"Deleted Beneficiary_Activity {ba.name}")


def scheduled_cleanup_user_survey():
    frappe.logger().info("Enqueuing user survey cleanup")
    frappe.enqueue(
        'connectiam.api.cleanup_jobs.rqjob_cleanup_user_survey',
        queue='long',
        timeout=300,
        event = 'rqjob_cleanup_user_survey',
        job_name='connectiam.api.cleanup_jobs.rqjob_cleanup_user_survey',
    )


def rqjob_cleanup_user_survey():
        frappe.logger().info("Running rqjob_cleanup_user_survey")
        
        # Get all Survey_User records
        survey_users = frappe.get_all('Survey_User', fields=['name', 'user_document', 'user_doctype', 'survey'])
        
        for su in survey_users:
            should_delete = False
            
            # Check if referenced user document exists
            if not frappe.db.exists(su.user_doctype, su.user_document):
                frappe.logger().info(f"{su.user_doctype} {su.user_document} not found for Survey_User {su.name}")
                should_delete = True
            
            # Check if survey exists
            if not frappe.db.exists('Survey', su.survey):
                frappe.logger().info(f"Survey {su.survey} not found for Survey_User {su.name}")
                should_delete = True
                
            if should_delete:
                frappe.delete_doc('Survey_User', su.name)
                frappe.db.commit()
                frappe.logger().info(f"Deleted Survey_User {su.name}")