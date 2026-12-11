import frappe
from frappe import _


def keep_bot_user_online():
    """
    Scheduled function that runs every 10 minutes to keep the bot user 
    always appearing online in Raven by refreshing their active status
    """
    try:
        # Get bot user from global settings
        bot_user = frappe.db.get_single_value("Connectiam Global Settings", "bot_user")
        
        if not bot_user:
            frappe.log_error("No bot_user configured in Connectiam Global Settings", "Bot Status")
            return
            
        # Check if bot user exists in Raven
        raven_user_exists = frappe.db.exists("Raven User", {"user": bot_user})
        if not raven_user_exists:
            frappe.log_error(f"Bot user {bot_user} does not exist as a Raven User", "Bot Status")
            return
            
        # Store current user to restore later
        current_user = frappe.session.user
        
        try:
            # Impersonate bot user temporarily
            frappe.set_user(bot_user)
            
            # Set bot user as active in Raven's cache system
            frappe.cache().set_value(
                f"user_session_{bot_user}", 
                bot_user, 
                expires_in_sec=900  # 15 minutes expiry
            )
            
            # Publish realtime update to notify all users that bot is online
            frappe.publish_realtime(
                "raven:user_active_state_updated",
                {"user": bot_user, "active": True},
            )
            
            print(f"Successfully refreshed bot user {bot_user} online status")
            
        finally:
            # Restore original user
            frappe.set_user(current_user)
            
    except Exception as e:
        frappe.log_error(
            f"Error keeping bot user online: {str(e)}",
            "Bot Status Error"
        )


def ensure_bot_user_always_online(doc, method=None):
    """
    Function to be called when the bot user is created or updated
    to ensure they always appear online
    """
    try:
        # Prefer value from the provided document (event hook), fallback to DB
        bot_user = getattr(doc, "bot_user", None) or frappe.db.get_single_value("Connectiam Global Settings", "bot_user")
        
        if not bot_user:
            return
            
        # Set bot user as active immediately
        frappe.cache().set_value(
            f"user_session_{bot_user}", 
            bot_user, 
            expires_in_sec=900
        )
        
        # Publish realtime update
        frappe.publish_realtime(
            "raven:user_active_state_updated",
            {"user": bot_user, "active": True},
        )
        
    except Exception as e:
        frappe.log_error(
            f"Error ensuring bot user always online: {str(e)}",
            "Bot Status Error"
        )


@frappe.whitelist()
def trigger_bot_online_status():
    """
    API endpoint to manually trigger bot user online status.
    Can be used for testing or troubleshooting.
    """
    try:
        keep_bot_user_online()
        return {"success": True, "message": "Bot user online status refreshed successfully"}
    except Exception as e:
        frappe.log_error(f"Error triggering bot online status: {str(e)}", "Bot Status API")
        return {"success": False, "message": f"Error: {str(e)}"} 