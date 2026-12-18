import frappe
from frappe import _
from frappe.utils import cint
import json

@frappe.whitelist(methods=["GET"])
def check_bot_channel_membership(channel_id, owner):
    """
    Check if the bot is a member of the specified channel
    
    Args:
        channel_id (str): The channel ID to check
        
    Returns:
        dict: Response indicating if the bot is a member and channel info
    """
    try:
        if not channel_id:
            return {
                "success": False,
                "error": "Missing required parameter: channel_id"
            }
        
        if not owner:
            return {
                "success": False,
                "error": "Missing required parameter: owner"
            }
            
        # Get the bot user from Connectiam Global Settings (permission-less)
        bot_user = frappe.db.get_single_value("Connectiam Global Settings", "bot_user")
        if not bot_user:
            return {
                "success": False,
                "error": "Bot user not configured in Connectiam Global Settings"
            }
        
        # check if the message originated from a bot to avoid retrofeeding
        if bot_user == owner:
            return {
                "success": False,
                "error": "A bot cannot respond to a bot"
            }
        
        # Check if the channel exists
        if not frappe.db.exists("Raven Channel", channel_id):
            return {
                "success": False,
                "error": "Channel does not exist"
            }
            
        # Get channel info
        channel = frappe.get_doc("Raven Channel", channel_id)
        
        # Check if the bot is a member of the channel
        is_member = False
        
        # If it's a direct message channel, check if the bot is one of the participants
        if channel.is_direct_message:
            # For DM channels, the channel_name is typically user1 _ user2
            participants = channel.channel_name.split(" _ ")
            is_member = bot_user in participants
        else:
            # For regular channels, check channel members
            is_member = frappe.db.exists(
                "Raven Channel Member",
                {
                    "channel_id": channel_id,
                    "user_id": bot_user
                }
            )

        # Check if this channel is associated with any activity
        activity = None
        activity_name = frappe.db.get_value("Activity", {"raven_channel": channel_id}, "name")
        if activity_name:
            activity_doc = frappe.get_doc("Activity", activity_name, ignore_permissions=True)
            activity = activity_doc.as_dict()
        
            if activity:
                activity = process_activity(activity)

        if is_member:
            # Get the owner's user roles
            owner_roles = frappe.get_all(
                "Has Role",
                filters={"parent": owner, "parenttype": "User"},
                fields=["role"]
            )
            role_list = [role.role for role in owner_roles]
            
            # Get the owner's Raven User information and nickname
            owner_nickname = None
            try:
                raven_user_name = frappe.db.get_value("Raven User", {"user": owner}, "name")
                if raven_user_name:
                    owner_nickname = frappe.get_cached_value("Raven User", raven_user_name, "full_name")
            except Exception as e:
                frappe.log_error(f"Error getting owner nickname: {str(e)}", "Raven AI Bot Error")
            
            # Get the owner's Connectiam workspaces
            owner_connectiam_workspaces = []
            try:
                owner_connectiam_workspaces = get_owner_connectiam_workspaces(owner)
            except Exception as e:
                frappe.log_error(f"Error getting owner Connectiam workspaces: {str(e)}", "Raven AI Bot Error")
            
            return {
                "success": True,
                "is_member": True,
                "channel_type": "direct_message" if channel.is_direct_message else "channel",
                "channel_name": channel.channel_name,
                "channel_id": channel_id,
                "owner_roles": role_list,
                "owner_nickname": owner_nickname,
                "owner_connectiam_workspaces": owner_connectiam_workspaces,
                "activity": activity
            }
        else:
            return {
                "success": False,
                "is_member": False,
                "error": "Bot is not a member of this channel"
            }
    
    except Exception as e:
        frappe.log_error(f"Error checking bot channel membership: {str(e)}", "Raven AI Bot Error")
        return {
            "success": False,
            "error": f"Error checking bot membership: {str(e)}"
        }

def process_activity(activity):
    if not activity:
        return None
    
    current_lang = frappe.local.lang
    
    try:
        # Get hobbies 
        hobbies = frappe.get_all('Child Hobby',
            filters={'parent': activity.get('name'), 'parenttype': 'Activity'},
            fields=['hobby']
        )
        # Convert list of hobby dicts to list of hobby names with safe translation
        activity['hobbies'] = []
        for h in hobbies:
                activity['hobbies'].append(_(h.hobby) if h.hobby else h.hobby)
        
        activity['is_owner'] = False

        # Get blueprint type from the activity's blueprint
        if activity.get('created_from_blueprint') and frappe.db.exists('Activity Blueprint', activity.get('created_from_blueprint')):
            blueprint_type = frappe.get_value('Activity Blueprint', activity.get('created_from_blueprint'), 'blueprint_type')
            activity['blueprint_type'] = blueprint_type

        if activity.get('volunteer') and frappe.db.exists('Volunteer', activity.get('volunteer')):
            volunteer_nickname = frappe.get_value('Volunteer', activity.get('volunteer'), 'nickname')
            activity['volunteer_who_organizes'] = volunteer_nickname 
            activity['volunteer'] = None

        # Get the activity address if it is celebrated on the community agent premises
        if activity.get('community_agents_premises') == True or activity.get('community_agents_premises') == 1:
            if activity.get('community_agent') and frappe.db.exists('Community Agent', activity.get('community_agent')):
                activity['address'] = frappe.get_value('Community Agent', activity.get('community_agent'), 'phys_address')
                activity['municipality'] = frappe.get_value('Community Agent', activity.get('community_agent'), 'municipality')

        if activity.get('municipality'):
            if frappe.db.exists('Municipality', activity.get('municipality')):
                municipi_doc = frappe.get_doc('Municipality', activity.get('municipality'), ignore_permissions=True)
                activity['municipality'] = {"municipi_name":municipi_doc.name, "municipality_display_name":municipi_doc.municipi_nom}

        if activity.get('community_agent') and frappe.db.exists('Community Agent', activity.get('community_agent')):
            community_agent_display_name = frappe.get_value('Community Agent', activity.get('community_agent'), 'display_name')
            activity['community_agent'] = {"community_agent_name":activity.get('community_agent'), "community_agent_display_name":community_agent_display_name }
        
        activity['doctype'] = "Activity"

        # Get number of accepted participants 
        accepted_participants = frappe.db.count('Beneficiary_Activity', 
            filters={
                'activity': activity.get('name'),
                'status': 'Accepted'
            }
        )
        activity['quantity_accepted_participants'] = accepted_participants

        # Handle image path
        if activity.get('image'):
            activity['image_url'] = activity.get('image')

        collective = None
        # Handle target_audience field to include both name and display name
        if activity.get('target_audience'):
            # Get the collective field from the Target Audience (Collective doctype)
            if frappe.db.exists('Collective', activity.get('target_audience')):
                collective = frappe.get_value('Collective', activity.get('target_audience'), 'collective')
                display_name = _(collective) if collective else collective
                activity['target_audience'] = display_name
        else:
            everyone_text = _("Everyone")
            activity['target_audience'] = everyone_text
            
            
    except Exception as e:
        # Log the error but don't fail completely
        frappe.log_error(f"Error processing activity {activity.get('name', 'unknown')}: {str(e)}", "Process Activity Error")
        # Return basic activity info at least
        activity['doctype'] = "Activity"
        activity['hobbies'] = []
        activity['is_owner'] = False
        activity['quantity_accepted_participants'] = 0
        
    finally:
        # Always restore the original language
        try:
            frappe.local.lang = current_lang
        except Exception:
            pass
            
    return activity


def get_owner_connectiam_workspaces(owner):
    """
    Return a list of Connectiam workspace names the given user belongs to,
    using the concrete fields defined in the DocTypes.
    """
    try:
        rows = frappe.get_all(
            "Connectiam Workspace Member",
            filters={"user": owner},
            fields=["workspace"],
        )

        workspace_names = sorted({row.get("workspace") for row in rows if row.get("workspace")})
        if not workspace_names:
            return []

        return workspace_names
    except Exception as e:
        frappe.log_error(f"Error fetching Connectiam workspaces for {owner}: {str(e)}", "Raven AI Bot Error")
        return []