import frappe

def get_user_workspace(user):
    if not user:
        user = frappe.session.user
    if not user:
        user = frappe.user.name
        
    # Handle API key authentication
    if frappe.get_request_header("Authorization"):
        # For API requests with key authentication, extract the actual user
        api_key = frappe.get_request_header("Authorization")
    workspace_members = frappe.get_all(
        "Connectiam Workspace Member", 
        filters={"user": user}, 
        fields=["workspace"],
        ignore_permissions=True
    )
    if workspace_members and len(workspace_members) > 0:
        return workspace_members[0].workspace
    else:
        return None

def beneficiary_query_permission(user):
    if not user:
        user = frappe.session.user
	
    """
        Only show beneficiaries that belong in the same workspace as the user
        then if the user is a referent, only show beneficiaries linked to the same communities
        Hence, we are adding a WHERE clause to the query, this affects get_list calls
    """
    # If user is a Referent, restrict to beneficiaries linked to the same communities
    try:
        roles = frappe.get_roles(user)
    except Exception:
        roles = []

    if ("Referent" in roles) and not (
        user == "Administrator" or frappe.session.user == "Administrator" or 'Manager' in roles or "System Manager" in roles
    ):
        # Select beneficiaries that share at least one community with the referent (now stored as User)
        escaped_user = frappe.db.escape(user)
        return (
            "`tabBeneficiary`.name in ("
            "select cbc.beneficiary from `tabChild Beneficiary - Community` cbc "
            "where cbc.parent in ("
            "select crc.parent from `tabChild Referent - Community` crc "
            f"where crc.user = {escaped_user}"
            ")"
            ")"
        )

    # Default behavior: filter by workspace
    user_workspace = get_user_workspace(user)
    if user_workspace:
        return f"`tabBeneficiary`.workspace = {frappe.db.escape(user_workspace)}"
    return f"`tabBeneficiary`.workspace = ""}"


def beneficiary_has_permission(doc, user=None, ptype=None):
    # If referent, only allow read/list if the beneficiary shares a community with the referent
    target_user = user or frappe.session.user
    try:
        roles = frappe.get_roles(target_user)
    except Exception:
        roles = []

    if ("Referent" in roles) and ptype in (None, "read", "report", "email", "print", "share") and not (
        target_user == "Administrator" or frappe.session.user == "Administrator" or 'Manager' in roles or "System Manager" in roles
    ):
        # Communities where this referent (now a User) participates
        community_names = frappe.get_all(
            "Child Referent - Community",
            filters={"user": target_user},
            pluck="parent",
            ignore_permissions=True,
        )
        if not community_names:
            return False

        # Check beneficiary is in any of those communities
        linked = frappe.db.exists(
            "Child Beneficiary - Community",
            {"parent": ("in", community_names), "beneficiary": doc.name},
        )
        return bool(linked)

    # Default behavior: workspace-based permissions
    user_workspace = get_user_workspace(target_user)
    # If it's a create operation and user has a workspace, allow it
    if ptype == "create" and user_workspace:
        return True
    return user_workspace == getattr(doc, "workspace", None)

def community_agent_query_permission(user):
    if not user:
        user = frappe.session.user
	
    """
        Only show beneficiaries that belong in the same workspace as the user
        Hence, we are adding a WHERE clause to the query, this affects get_list calls
    """
    # Get the user's workspace
    user_workspace = get_user_workspace(user)

    if user_workspace:
        return f"`tabCommunity Agent`.workspace = {frappe.db.escape(user_workspace)}"
    
    return f"`tabCommunity Agent`.workspace = ""}"

def community_agent_has_permission(doc, user=None, ptype=None):
    # Resolve target user and workspace
    target_user = user or frappe.session.user
    user_workspace = get_user_workspace(target_user)

    # Allow create if the user has a workspace
    if ptype == "create" and user_workspace:
        return True

    # If doc is new/unsaved (temporary name, __islocal or no workspace yet),
    # treat write/read like create so attachments and early edits work
    
    is_new_doc = doc.is_new()
    
    if is_new_doc and user_workspace and ptype in (None, "read", "write"):
        return True

    # Existing documents: require workspace match
    return user_workspace == getattr(doc, "workspace", None)

def general_communication_query_permission(user):
    if not user:
        user = frappe.session.user
	
    """
        Only show beneficiaries that belong in the same workspace as the user
        Hence, we are adding a WHERE clause to the query, this affects get_list calls
    """
    # Get the user's workspace
    user_workspace = get_user_workspace(user)

    if user_workspace:
        return f"`tabGeneral Communication`.workspace = {frappe.db.escape(user_workspace)}"
    
    return f"`tabGeneral Communication`.workspace = ""}"
    
def general_communication_has_permission(doc, user=None, ptype=None):
    # Get the user's workspace
    user_workspace = get_user_workspace(user)
    
    # If it's a create operation and user has a workspace, allow it
    if ptype == "create" and user_workspace:
        return True
    
    if user_workspace == doc.workspace:
        return True
    else:
        return False

def activity_query_permission(user):
    if not user:
        user = frappe.session.user
	
    """
        Only show beneficiaries that belong in the same workspace as the user
        Hence, we are adding a WHERE clause to the query, this affects get_list calls
    """
    # Get the user's workspace
    user_workspace = get_user_workspace(user)

    if user_workspace:
        return f"`tabActivity`.workspace = {frappe.db.escape(user_workspace)}"
    
    return f"`tabActivity`.workspace = ""}"

def activity_has_permission(doc, user=None, ptype=None):
    # Resolve target user and workspace
    target_user = user or frappe.session.user
    user_workspace = get_user_workspace(target_user)

    # Allow create if the user has a workspace
    if ptype == "create" and user_workspace:
        return True

    # If the document is new/unsaved (temporary name or no workspace yet),
    # allow read/write like create so attachments on new form work
    try:
        is_new_doc = doc.is_new()
    except Exception:
        docname = getattr(doc, "name", "") or ""
        is_new_doc = False
    if not is_new_doc:
        docname = getattr(doc, "name", "") or ""
        is_new_doc = bool(getattr(doc, "__islocal", None) or docname.startswith("new-") or not docname)

    if is_new_doc and user_workspace and ptype in (None, "read", "write"):
        return True

    # Existing documents require workspace match
    return user_workspace == getattr(doc, "workspace", None)

def volunteer_query_permission(user):
    if not user:
        user = frappe.session.user
	
    """
        Only show beneficiaries that belong in the same workspace as the user
        Hence, we are adding a WHERE clause to the query, this affects get_list calls
    """
    # Get the user's workspace
    user_workspace = get_user_workspace(user)

    if user_workspace:
        return f"`tabVolunteer`.workspace = {frappe.db.escape(user_workspace)}"
    
    return f"`tabVolunteer`.workspace = ""}"

def volunteer_has_permission(doc, user=None, ptype=None):
    # Get the user's workspace
    user_workspace = get_user_workspace(user)
    
    # If it's a create operation and user has a workspace, allow it
    if ptype == "create" and user_workspace:
        return True
    
    if user_workspace == doc.workspace:
        return True
    else:
        return False

def dynamizer_query_permission(user):
    if not user:
        user = frappe.session.user

    user_workspace = get_user_workspace(user)
    if user_workspace:
        return f"`tabDynamizer`.workspace = {frappe.db.escape(user_workspace)}"
    return f"`tabDynamizer`.workspace = ""}"

def dynamizer_has_permission(doc, user=None, ptype=None):
    user_workspace = get_user_workspace(user)
    if ptype == "create" and user_workspace:
        return True
    if user_workspace == doc.workspace:
        return True
    else:
        return False

def referent_query_permission(user):
    if not user:
        user = frappe.session.user

    user_workspace = get_user_workspace(user)
    if user_workspace:
        return f"`tabReferent`.workspace = {frappe.db.escape(user_workspace)}"
    return f"`tabReferent`.workspace = ""}"

def referent_has_permission(doc, user=None, ptype=None):
    user_workspace = get_user_workspace(user)
    if ptype == "create" and user_workspace:
        return True
    if user_workspace == doc.workspace:
        return True
    else:
        return False

def community_query_permission(user):
    if not user:
        user = frappe.session.user
    # If user is a Referent but not a Manager/Admin/System Manager, restrict to communities
    # where they are explicitly linked as a referent
    try:
        roles = frappe.get_roles(user)
    except Exception:
        roles = []

    if ("Referent" in roles) and not (
        user == "Administrator" or frappe.session.user == "Administrator" or "System Manager" in roles or "Manager" in roles
    ):
        escaped_user = frappe.db.escape(user)
        return (
            "`tabCommunity`.name in ("
            "select crc.parent from `tabChild Referent - Community` crc "
            f"where crc.user = {escaped_user}"
            ")"
        )

    # Default: filter by workspace
    user_workspace = get_user_workspace(user)
    if user_workspace:
        return f"`tabCommunity`.workspace = {frappe.db.escape(user_workspace)}"
    return f"`tabCommunity`.workspace = ""}"

def community_has_permission(doc, user=None, ptype=None):
    # Resolve target user and roles
    target_user = user or frappe.session.user
    try:
        roles = frappe.get_roles(target_user)
    except Exception:
        roles = []

    # If referent (but not Manager/Admin/System Manager), only allow read-like operations
    # when the user is linked to the community as a referent
    if ("Referent" in roles) and ptype in (None, "read", "report", "email", "print", "share") and not (
        target_user == "Administrator" or frappe.session.user == "Administrator" or "System Manager" in roles or "Manager" in roles
    ):
        linked = frappe.db.exists(
            "Child Referent - Community",
            {"parent": doc.name, "user": target_user},
        )
        return bool(linked)

    # Default workspace-based permissions
    user_workspace = get_user_workspace(target_user)
    if ptype == "create" and user_workspace:
        return True
    return user_workspace == getattr(doc, "workspace", None)

def survey_user_query_permission(user):
    if not user:
        user = frappe.session.user
	
    # Get the user's workspace
    user_workspace = get_user_workspace(user)

    if user_workspace:
        return f"`tabSurvey_User`.workspace = {frappe.db.escape(user_workspace)}"
    
    return f"`tabSurvey_User`.workspace = ""}"

def survey_user_has_permission(doc, user=None, ptype=None): 
    # Get the user's workspace
    user_workspace = get_user_workspace(user)
    
    # If it's a create operation and user has a workspace, allow it
    if ptype == "create" and user_workspace:
        return True

    if doc.is_new():
        return True
        
    if user_workspace == doc.workspace:
        return True
    else:
        return False

def beneficiary_activity_query_permission(user):
    if not user:
        user = frappe.session.user

    # Get the user's workspace
    user_workspace = get_user_workspace(user)

    if user_workspace:
        return f"`tabBeneficiary_Activity`.workspace = {frappe.db.escape(user_workspace)}"
    
    return f"`tabBeneficiary_Activity`.workspace = ""}"

def beneficiary_activity_has_permission(doc, user=None, ptype=None):
    # Get the user's workspace
    user_workspace = get_user_workspace(user)
    
    # If it's a create operation and user has a workspace, allow it
    if ptype == "create" and user_workspace:
        return True
    
    if user_workspace == doc.workspace:
        return True
    else:
        return False

def entity_volunteer_commitment_query_permission(user):
    if not user:
        user = frappe.session.user

    # Get the user's workspace
    user_workspace = get_user_workspace(user)

    if user_workspace:
        return f"`tabEntity - Volunteer Commitment`.workspace = {frappe.db.escape(user_workspace)}"
    
    return f"`tabEntity - Volunteer Commitment`.workspace = ""}"

def entity_volunteer_commitment_has_permission(doc, user=None, ptype=None):
    # Get the user's workspace
    user_workspace = get_user_workspace(user)
    
    # If it's a create operation and user has a workspace, allow it
    if ptype == "create" and user_workspace:
        return True
    
    if user_workspace == doc.workspace:
        return True
    else:
        return False

def community_agent_commitment_query_permission(user):
    if not user:
        user = frappe.session.user
	
    # Get the user's workspace
    user_workspace = get_user_workspace(user)

    if user_workspace:
        return f"`tabComunity Agent Commitment`.workspace = {frappe.db.escape(user_workspace)}"
    
    return f"`tabComunity Agent Commitment`.workspace = ""}"

def community_agent_commitment_has_permission(doc, user=None, ptype=None):
    # Get the user's workspace
    user_workspace = get_user_workspace(user)
    
    # If it's a create operation and user has a workspace, allow it
    if ptype == "create" and user_workspace:
        return True
    
    if user_workspace == doc.workspace:
        return True
    else:
        return False

def qualitative_interview_query_permission(user):
    if not user:
        user = frappe.session.user
    # Get the user's workspace
    user_workspace = get_user_workspace(user)

    if user_workspace:
        return f"`tabQualitative Interview`.workspace = {frappe.db.escape(user_workspace)}"
    
    return f"`tabQualitative Interview`.workspace = ""}"

def qualitative_interview_has_permission(doc, user=None, ptype=None): 
    # Get the user's workspace
    user_workspace = get_user_workspace(user)
    
    # If it's a create operation and user has a workspace, allow it
    if ptype == "create" and user_workspace:
        return True
    
    if user_workspace == doc.workspace:
        return True
    else:
        return False


def activity_blueprint_query_permission(user):
    if not user:
        user = frappe.session.user
	
    # Get the user's workspace
    user_workspace = get_user_workspace(user)

    if user_workspace:
        return f"`tabActivity Blueprint`.workspace = {frappe.db.escape(user_workspace)}"
    
    return f"`tabActivity Blueprint`.workspace = ""}"

def activity_blueprint_has_permission(doc, user=None, ptype=None):
    # Resolve target user and workspace
    target_user = user or frappe.session.user
    user_workspace = get_user_workspace(target_user)

    # Allow create if the user has a workspace
    if ptype == "create" and user_workspace:
        return True

    # If the document is new/unsaved (temporary name or no workspace yet),
    # treat read/write like create so early attachments work
   
    is_new_doc = doc.is_new()
   
    if is_new_doc and user_workspace and ptype in (None, "read", "write"):
        return True

    # Existing documents require workspace match
    return user_workspace == getattr(doc, "workspace", None)

def survey_query_permission(user):
    if not user:
        user = frappe.session.user

    # Get the user's workspace
    user_workspace = get_user_workspace(user)

    if user_workspace:
        return f"`tabSurvey`.workspace = {frappe.db.escape(user_workspace)}"
    
    return f"`tabSurvey`.workspace = ""}"

def survey_has_permission(doc, user=None, ptype=None):
    # Get the user's workspace
    user_workspace = get_user_workspace(user)
    
    # If it's a create operation and user has a workspace, allow it
    if ptype == "create" and user_workspace:
        return True
    
    if user_workspace == doc.workspace:
        return True
    else:
        return False

def user_query_permission(user):
    if not user:
        user = frappe.session.user
    
    # Allow admin and System Managers to see all
    if user == "Administrator" or frappe.session.user == "Administrator" or "System Manager" in frappe.get_roles(user):
        return ""

    # Get the user's workspace
    user_workspace = get_user_workspace(user)

    if user_workspace:
        # Get all users in the same workspace
        workspace_members = frappe.get_all(
            "Connectiam Workspace Member",
            filters={"workspace": user_workspace},
            fields=["user"],
            ignore_permissions=True
        )
        user_list = [f"'{member.user}'" for member in workspace_members]
        return f"`tabUser`.name in ({','.join(user_list)})"
    
    return "`tabUser`.name = ''"

def role_query_permission(user):
    if not user:
        user = frappe.session.user

    # Administrator can see all roles
    if user == "Administrator" or frappe.session.user == "Administrator":
        return ""

    # Limit roles to those allowed in the user's workspace
    user_workspace = get_user_workspace(user)
    if not user_workspace:
        return "1=0"

    allowed_roles = frappe.get_all(
        "Workspace Role",
        filters={"parent": user_workspace, "parenttype": "Connectiam Workspace"},
        pluck="role",
        ignore_permissions=True,
    )

    if not allowed_roles:
        # If none explicitly allowed, hide all (conservative)
        return "1=0"

    role_list = ",".join([frappe.db.escape(r) for r in allowed_roles])
    return f"`tabRole`.name in ({role_list})"

def role_has_permission(doc, user=None, ptype=None):
    # Administrator sees all
    target_user = user or frappe.session.user
    if target_user == "Administrator" or frappe.session.user == "Administrator":
        return True

    user_workspace = get_user_workspace(target_user)
    if not user_workspace:
        return False

    exists = frappe.db.exists(
        "Workspace Role",
        {"parent": user_workspace, "parenttype": "Connectiam Workspace", "role": doc.name},
    )
    return bool(exists)

def user_has_permission(doc, user=None, ptype=None):
    # Allow admin and System Managers to see all
    if user == "Administrator" or frappe.session.user == "Administrator" or "System Manager" in frappe.get_roles(user):
        return True
    
    # Get the user's workspace
    user_workspace = get_user_workspace(user)

     # If it's a create operation and user has a workspace, allow it
    if ptype == "create" and user_workspace:
        return True

    if user_workspace:
        # Check if the target user is in the same workspace
        is_member = frappe.db.exists(
            "Connectiam Workspace Member",
            {
                "workspace": user_workspace,
                "user": doc.name
            }
        )
        return bool(is_member)
    
    return False

def survey_question_query_permission(user):
    if not user:
        user = frappe.session.user

    # Get the user's workspace
    user_workspace = get_user_workspace(user)

    if user_workspace:
        return f"`tabSurvey Question`.workspace = {frappe.db.escape(user_workspace)}"
    
    return f"`tabSurvey Question`.workspace = ""}"

def survey_has_permission(doc, user=None, ptype=None):
    # Get the user's workspace
    user_workspace = get_user_workspace(user)
    
    # If it's a create operation and user has a workspace, allow it
    if ptype == "create" and user_workspace:
        return True
    
    if user_workspace == doc.workspace:
        return True
    else:
        return False
    
def raven_user_query_permission(user):
    if not user:
        user = frappe.session.user
    
    # Allow admin and System Managers to see all
    if user == "Administrator" or frappe.session.user == "Administrator" or "System Manager" in frappe.get_roles(user):
        return ""

    # Get the user's Connectiam workspace
    user_workspace = get_user_workspace(user)

    if user_workspace:
        # Get all users in the same Connectiam workspace
        workspace_members = frappe.get_all(
            "Connectiam Workspace Member",
            filters={"workspace": user_workspace},
            fields=["user"],
            ignore_permissions=True
        )
        
        if workspace_members:
            user_list = [f"'{member.user}'" for member in workspace_members]
            return f"`tabRaven User`.user in ({','.join(user_list)})"
    
    return "`tabRaven User`.name = ''"

def raven_user_has_permission(doc, user=None, ptype=None):
    # Allow admin and System Managers to see all
    if user == "Administrator" or frappe.session.user == "Administrator" or "System Manager" in frappe.get_roles(user):
        return True
    
    # Get the user's Connectiam workspace
    user_workspace = get_user_workspace(user)

     # If it's a create operation and user has a workspace, allow it
    if ptype == "create" and user_workspace:
        return True
    
    # For write permissions, only allow if user is the owner
    if ptype in ["write", "delete"]:
        return doc.owner == user
    
    if user_workspace:
        # Check if the Raven User's user is in the same Connectiam workspace
        is_member = frappe.db.exists(
            "Connectiam Workspace Member",
            {
                "workspace": user_workspace,
                "user": doc.user
            }
        )
        return bool(is_member)
    
    return False

def coordinator_query_permission(user):
    if not user:
        user = frappe.session.user
	
    # Get the user's workspace
    user_workspace = get_user_workspace(user)

    if user_workspace:
        return f"`tabCoordinator`.workspace = {frappe.db.escape(user_workspace)}"
    
    return f"`tabCoordinator`.workspace = ""}" 

def coordinator_has_permission(doc, user=None, ptype=None):
    # Get the user's workspace
    user_workspace = get_user_workspace(user)
    
    if ptype == "create" and user_workspace:
        return True
    
    if user_workspace == doc.workspace:
        return True
    else:
        return False

def survey_scheduling_query_permission(user):
    if not user:
        user = frappe.session.user

    # Get the user's workspace
    user_workspace = get_user_workspace(user)

    if user_workspace:
        return f"`tabSurvey Scheduling`.workspace = {frappe.db.escape(user_workspace)}"
    
    return f"`tabSurvey Scheduling`.workspace = ""}"


def survey_scheduling_has_permission(doc, user=None, ptype=None):
    # Get the user's workspace
    user_workspace = get_user_workspace(user)

    # If it's a create operation and user has a workspace, allow it
    if ptype == "create" and user_workspace:
        return True

    if user_workspace == doc.workspace:
        return True
    else:
        return False

def calendar_event_query_permission(user):
    if not user:
        user = frappe.session.user

    # Get the user's workspace
    user_workspace = get_user_workspace(user)

    if user_workspace:
        return f"`tabCalendar Event`.workspace = {frappe.db.escape(user_workspace)}"
    
    return f"`tabCalendar Event`.workspace = ""}"


def calendar_event_has_permission(doc, user=None, ptype=None):
    # Get the user's workspace
    user_workspace = get_user_workspace(user)
    
    # Allow create if user has a workspace
    if ptype == "create" and user_workspace:
        return True
    
    return user_workspace == getattr(doc, "workspace", None)

def hobby_query_permission(user):
    if not user:
        user = frappe.session.user
    user_workspace = get_user_workspace(user)
    if user_workspace:
        return f"`tabHobby`.workspace = {frappe.db.escape(user_workspace)}"
    return f"`tabHobby`.workspace = ""}"


def hobby_has_permission(doc, user=None, ptype=None):
    user_workspace = get_user_workspace(user)
    if ptype == "create" and user_workspace:
        return True
    return user_workspace == getattr(doc, "workspace", None)

def expertise_query_permission(user):
    if not user:
        user = frappe.session.user
    user_workspace = get_user_workspace(user)
    if user_workspace:
        return f"`tabExpertise`.workspace = {frappe.db.escape(user_workspace)}"
    return f"`tabExpertise`.workspace = ""}"


def expertise_has_permission(doc, user=None, ptype=None):
    user_workspace = get_user_workspace(user)
    if ptype == "create" and user_workspace:
        return True
    return user_workspace == getattr(doc, "workspace", None)

def skill_query_permission(user):
    if not user:
        user = frappe.session.user
    user_workspace = get_user_workspace(user)
    if user_workspace:
        return f"`tabSkill`.workspace = {frappe.db.escape(user_workspace)}"
    return f"`tabSkill`.workspace = ""}"


def skill_has_permission(doc, user=None, ptype=None):
    user_workspace = get_user_workspace(user)
    if ptype == "create" and user_workspace:
        return True
    return user_workspace == getattr(doc, "workspace", None)

def community_agent_type_query_permission(user):
    if not user:
        user = frappe.session.user
    user_workspace = get_user_workspace(user)
    if user_workspace:
        return f"`tabCommunity Agent Type`.workspace = {frappe.db.escape(user_workspace)}"
    return f"`tabCommunity Agent Type`.workspace = ""}"


def community_agent_type_has_permission(doc, user=None, ptype=None):
    user_workspace = get_user_workspace(user)
    if ptype == "create" and user_workspace:
        return True
    return user_workspace == getattr(doc, "workspace", None)

def contribution_type_query_permission(user):
    if not user:
        user = frappe.session.user
    user_workspace = get_user_workspace(user)
    if user_workspace:
        return f"`tabContribution Type`.workspace = {frappe.db.escape(user_workspace)}"
    return f"`tabContribution Type`.workspace = ""}"


def contribution_type_has_permission(doc, user=None, ptype=None):
    user_workspace = get_user_workspace(user)
    if ptype == "create" and user_workspace:
        return True
    return user_workspace == getattr(doc, "workspace", None)


def service_query_permission(user):
    if not user:
        user = frappe.session.user
    user_workspace = get_user_workspace(user)
    if user_workspace:
        return f"`tabService`.workspace = {frappe.db.escape(user_workspace)}"
    return f"`tabService`.workspace = ""}"


def service_has_permission(doc, user=None, ptype=None):
    user_workspace = get_user_workspace(user)
    if ptype == "create" and user_workspace:
        return True
    return user_workspace == getattr(doc, "workspace", None)


def resource_query_permission(user):
    if not user:
        user = frappe.session.user
    user_workspace = get_user_workspace(user)
    if user_workspace:
        return f"`tabResource`.workspace = {frappe.db.escape(user_workspace)}"
    return f"`tabResource`.workspace = ""}"


def resource_has_permission(doc, user=None, ptype=None):
    user_workspace = get_user_workspace(user)
    if ptype == "create" and user_workspace:
        return True
    return user_workspace == getattr(doc, "workspace", None)


def collective_query_permission(user):
    if not user:
        user = frappe.session.user
    user_workspace = get_user_workspace(user)
    if user_workspace:
        return f"`tabCollective`.workspace = {frappe.db.escape(user_workspace)}"
    return f"`tabCollective`.workspace = ""}"


def collective_has_permission(doc, user=None, ptype=None):
    user_workspace = get_user_workspace(user)
    if ptype == "create" and user_workspace:
        return True
    return user_workspace == getattr(doc, "workspace", None)

def program_phase_query_permission(user):
    if not user:
        user = frappe.session.user
    user_workspace = get_user_workspace(user)
    if user_workspace:
        return f"`tabProgram Phase`.workspace = {frappe.db.escape(user_workspace)}"
    return f"`tabProgram Phase`.workspace = ""}"


def program_phase_has_permission(doc, user=None, ptype=None):
    user_workspace = get_user_workspace(user)
    if ptype == "create" and user_workspace:
        return True
    return user_workspace == getattr(doc, "workspace", None)

def custom_field_query_permission(user):
    if not user:
        user = frappe.session.user
    # Allow admins to see all
    #if user == "Administrator" or "System Manager" in frappe.get_roles(user):
        #return "1=1"
    # If mapping doctype is not installed yet, don't filter to avoid errors
 

    user_workspace = get_user_workspace(user)
    if not user_workspace:
        return "1=0"

    linked_names = frappe.get_all(
        "Workspace Custom Field",
        filters={"workspace": user_workspace},
        pluck="custom_field",
        ignore_permissions=True,
    )

    print(linked_names)
    if not linked_names:
        return "1=0"
    escaped_list = ",".join([frappe.db.escape(name) for name in linked_names])
    return f"`tabCustom Field`.`name` in ({escaped_list})"



def custom_field_has_permission(doc, user=None, ptype=None):
    # Allow admins
    #if (user or frappe.session.user) == "Administrator" or "System Manager" in frappe.get_roles(user or frappe.session.user):
        #return True
    # If mapping doctype is not installed yet, fall back to allow

    user_workspace = get_user_workspace(user)
    # Allow create if user has a workspace (it will be auto-linked)
    if ptype == "create":
        return bool(user_workspace)
    if not user_workspace:
        return False
    is_linked = frappe.db.exists(
        "Workspace Custom Field",
        {"workspace": user_workspace, "custom_field": doc.name},
    )
    return bool(is_linked)
