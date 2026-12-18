import frappe

def execute():
    """Add reminder_sent field to existing Activity records"""
    try:
        # Add the reminder_sent field to all existing Activity records
        activities = frappe.get_all("Activity", fields=["name"])
        
        for activity in activities:
            # Set reminder_sent to 0 for all existing activities
            frappe.db.set_value("Activity", activity.name, "reminder_sent", 0, update_modified=False)
        
        frappe.db.commit()
        print(f"Successfully added reminder_sent field to {len(activities)} Activity records")
        
    except Exception as e:
        print(f"Error in migration: {str(e)}")
        frappe.log_error(f"Error adding reminder_sent field to Activity records: {str(e)}", "Migration Error") 