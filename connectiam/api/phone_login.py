import frappe
import hmac
import hashlib
import json
from datetime import timedelta
from frappe.utils import get_url, now_datetime, get_datetime
from frappe import _
import secrets
import base64
from sinch import SinchClient
from frappe.rate_limiter import rate_limit


# Constants
LOGIN_LINK_EXPIRY_MINUTES = 180

SINCH_KEY_ID = frappe.conf.get('sinch_key_id')
SINCH_KEY_SECRET = frappe.conf.get('sinch_key_secret')
SINCH_PROJECT_ID = frappe.conf.get('sinch_project_id')
SINCH_PHONE_NUMBER = frappe.conf.get('sinch_phone_number')
APP_URL_SCHEME = "connectiam"  # Your app's URL scheme

def generate_secure_token():
    """Generate a shorter secure token for the login link"""
    # Using 16 bytes (128 bits) instead of 32 for shorter token
    return secrets.token_urlsafe(16)

def create_login_link(user, phone_number):
    """Create a secure login link with embedded token"""
    token = generate_secure_token()
    expiry = now_datetime() + timedelta(minutes=LOGIN_LINK_EXPIRY_MINUTES)
    
    # Store the token in cache with user info and expiry
    frappe.cache().set_value(
        f"login_link_{token}",
        {
            "user": user,
            "phone": phone_number,
            "expires_at": expiry.strftime('%Y-%m-%d %H:%M:%S')
        },
        expires_in_sec=LOGIN_LINK_EXPIRY_MINUTES * 60  # Convert minutes to seconds
    )
    
    # Create a shorter link that the app can intercept
    base_url = frappe.utils.get_url()
    login_link = f"{base_url}/phone_login?token={token}"
    
    return login_link

PHONE_LOOKUP_DOCTYPES = ("Beneficiary", "Volunteer", "Coordinator", "Dynamizer", "Referent")


def _canonical_phone(value):
    """Reduce a phone string to digits only so equivalent formats compare equal."""
    return "".join(c for c in (value or "") if c.isdigit())


def find_user_by_phone(phone_number=None):
    """Return the enabled frappe_user linked to phone_number, comparing on digits only."""
    target = _canonical_phone(phone_number)
    if not target:
        return None

    for doctype in PHONE_LOOKUP_DOCTYPES:
        rows = frappe.get_all(
            doctype,
            filters={"mobile": ["is", "set"]},
            fields=["mobile", "frappe_user"],
        )
        for row in rows:
            if _canonical_phone(row.mobile) != target:
                continue
            if row.frappe_user and frappe.db.get_value("User", row.frappe_user, "enabled"):
                return row.frappe_user

    return None

@rate_limit(key="phone_number", limit=3, seconds=60 * 5, ip_based=False)
def send_sms_with_rate_limit(phone_number, login_link):
    """
    Send SMS with rate limiting - only called when SMS is actually being sent
    """
    try:
        # Send SMS via Sinch SDK
        sinch_client = SinchClient(
            key_id=SINCH_KEY_ID,
            key_secret=SINCH_KEY_SECRET,
            project_id=SINCH_PROJECT_ID
        )
        
        # Use the batch API but with proper parameters to avoid multiple sends
        send_batch_response = sinch_client.sms.batches.send(
            body=_("Inicia sesión en Connectiam: {}").format(login_link),
            to=[phone_number],
            from_=SINCH_PHONE_NUMBER,
            delivery_report="none",
        )
        
        # Log the response for debugging
        frappe.logger().info(f"Sinch SMS sent successfully: {send_batch_response}")
        
        return True
        
    except Exception as e:
        frappe.log_error(
            message=f"Error sending SMS via Sinch: {str(e)}",
            title="Sinch SMS Error"
        )
        frappe.throw(_("Error sending SMS. Please try again later."))

@frappe.whitelist(allow_guest=True, methods=["POST"])
def request_login_link(phone_number):
    """
    Request a login link via SMS - validates input but only rate limits on actual SMS send
    """
    if not all([SINCH_KEY_ID, SINCH_KEY_SECRET, SINCH_PROJECT_ID, SINCH_PHONE_NUMBER]):
        frappe.throw(_("Sinch configuration variables are not set. Please check your settings."))
    
    # Find user associated with phone number
    if not phone_number:
        frappe.throw(_("Phone number is required"))

    # Validate phone number format
    if not phone_number.startswith("+"):
        frappe.throw(_("Phone number must start with country code (e.g., +34)"))

    # Clean phone number but preserve + prefix
    phone_number = "+" + ''.join(filter(str.isdigit, phone_number))
    user = find_user_by_phone(phone_number)
    
    if not user:
        frappe.throw(_("No user found with this phone number"))
    
    # Generate login link
    login_link = create_login_link(user, phone_number)
    
    # Send SMS with rate limiting - this is where rate limiting is applied
    send_sms_with_rate_limit(phone_number, login_link)
    
    return {
        "status": "success",
        "message": _("Login link sent successfully")
    }

@frappe.whitelist(allow_guest=True, methods=["GET"])
def verify_login_link(token):
    """
    Verify the login link token and create a session for the user
    """
    if not token:
        frappe.throw(_("Invalid login link"))

    # Get stored data from cache
    cached_data = frappe.cache().get_value(f"login_link_{token}")
    if not cached_data:
        frappe.throw(_("Login link has expired or is invalid"))

    # cached_data is now guaranteed to not be None
    user = cached_data.get("user")
    expires_at_str = cached_data.get("expires_at")
    
    if not user or not expires_at_str:
        frappe.throw(_("Invalid login link data"))
        
    expires_at = get_datetime(expires_at_str)
    if not expires_at:
        frappe.throw(_("Invalid expiry time in login link"))

    # Check expiry
    if now_datetime() > expires_at:
        frappe.cache().delete_value(f"login_link_{token}")
        frappe.throw(_("Login link has expired"))

    try:
        # Get user document
        user_doc = frappe.get_doc("User", user)
        if not user_doc.enabled:
            frappe.throw(_("User account is disabled"))

        # Delete the used token
        frappe.cache().delete_value(f"login_link_{token}")

        # Create session
        frappe.local.login_manager.login_as(user)
        
        # Get comprehensive boot info for client applications
        from frappe.sessions import get as get_bootinfo
        bootinfo = get_bootinfo()
        
        # Get user info
        user_info = frappe.get_cached_value(
            "User",
            user,
            ["user_type", "first_name", "last_name", "user_image", "default_workspace"],
            as_dict=True
        )
        
        # Get user roles - important for client applications
        user_roles = frappe.get_roles(user)
        
        full_name = " ".join(filter(None, [user_info.first_name, user_info.last_name]))
        
        # Set response in Frappe's standard format with boot info
        frappe.local.response["message"] = "Logged In"
        frappe.local.response["full_name"] = full_name
        frappe.local.response["user"] = user
        frappe.local.response["roles"] = user_roles
        frappe.local.response["bootinfo"] = bootinfo
        
        # Set home page based on user type
        if user_info.user_type == "Website User":
            frappe.local.response["home_page"] = frappe.get_default_path() or "/" + frappe.get_home_page()
        else:
            default_workspace = user_info.default_workspace
            if default_workspace:
                frappe.local.response["home_page"] = "/app/" + frappe.desk.utils.slug(default_workspace)
            else:
                frappe.local.response["home_page"] = frappe.get_default_path() or "/app"
        
        # Check for redirect after login
        if redirect_to := frappe.cache.hget("redirect_after_login", user):
            frappe.local.response["redirect_to"] = redirect_to
            frappe.cache.hdel("redirect_after_login", user)
            
        return frappe.local.response

    except Exception as e:
        frappe.log_error(
            message=f"Error during login link verification: {str(e)}",
            title="Login Link Verification Error"
        )
        frappe.throw(_("Error during authentication. Please try again."))