import frappe
from frappe import _


def _evaluate_and_notify_alarm_for_survey_user(survey_user_doc):
    """
    Evaluate survey alarm configuration on the linked Survey and notify via Raven if triggered.
    - Only process if finished_date is set
    - Skip if alarm already triggered
    - Checks Survey.enable_alarm, Survey.threshold_condition, Survey.threshold
    - Compares Survey_User.total_value against threshold
    - Routes notifications per requirements
    """
    
    try:
        if not getattr(survey_user_doc, "finished_date", None):
            return
        
        # Avoid re-processing already evaluated surveys
        if getattr(survey_user_doc, "alarm_evaluated", 0):
            return
        
        # Load linked Survey
        if not survey_user_doc.survey or not frappe.db.exists("Survey", survey_user_doc.survey):
            return
        
        survey_doc = frappe.get_doc("Survey", survey_user_doc.survey)
        
        if not getattr(survey_doc, "enable_alarm", 0):
            return

        condition = getattr(survey_doc, "threshold_condition", None)
        threshold = getattr(survey_doc, "threshold", None)
        if threshold is None or condition not in ("value <= threshold", "value > threshold"):
            return
        
        
        survey_user_doc.compute_total_value()
        total_value = getattr(survey_user_doc, "total_value", None)

        
        if total_value is None:
            return

        triggered = False
        try:
            t = int(threshold)
            v = int(total_value)
            if condition == "value <= threshold":
                triggered = v <= t
            elif condition == "value > threshold":
                triggered = v > t
        except Exception:
            return

        if not triggered:
            # mark as evaluated
            try:
                frappe.db.set_value("Survey_User", survey_user_doc.name, "alarm_evaluated", 1, update_modified=True)
                frappe.db.commit()
            except Exception:
                pass
            return

        # Resolve bot user
        bot_user = frappe.db.get_single_value("Connectiam Global Settings", "bot_user")
        if not bot_user:
            return
        
        current_user = frappe.session.user
        current_lang = frappe.local.lang

        try:
            # Default to Spanish for consistency; recipients' DM language may override
            frappe.local.lang = "es"
            frappe.set_user(bot_user)
            
            recipients = set()
            # Resolve responder's frappe user id for later use (name, workspace)
            responder_user_id = None
            if survey_user_doc.user_doctype and survey_user_doc.user_document and frappe.db.exists(survey_user_doc.user_doctype, survey_user_doc.user_document):
                if survey_user_doc.user_doctype == "User":
                    responder_user_id = survey_user_doc.user_document
                else:
                    responder_user_id = frappe.get_value(survey_user_doc.user_doctype, survey_user_doc.user_document, "frappe_user")
            # Case 1: Responder is a Beneficiary
            if survey_user_doc.user_doctype == "Beneficiary" and survey_user_doc.user_document and frappe.db.exists("Beneficiary", survey_user_doc.user_document):
              
                beneficiary_id = survey_user_doc.user_document
                # Find communities containing this beneficiary via child table
                comm_rows = frappe.get_all(
                    "Child Beneficiary - Community",
                    filters={"beneficiary": beneficiary_id},
                    fields=["parent"],
                )

                for cr in comm_rows:
                    # For each community, get referents table entries
                    rows = frappe.get_all(
                        "Child Referent - Community",
                        filters={"parent": cr.parent},
                        fields=["user"],
                    )

                    for r in rows:
                        # referent -> user id via frappe_user
                        user_id = r.user
                        if user_id:
                            recipients.add(user_id)
            else:
                # Case 2: Responder is not a Beneficiary
                # Determine workspace: prefer Survey_User.workspace; else infer from dynamizer (if responder is a Dynamizer)
                workspace = getattr(survey_user_doc, "workspace", None)
                # Find the user's frappe user id (if the doc has frappe_user) to look up workspace membership if needed
                # (Computed above when possible)
                if (not responder_user_id) and survey_user_doc.user_doctype and survey_user_doc.user_document and frappe.db.exists(survey_user_doc.user_doctype, survey_user_doc.user_document):
                    responder_user_id = frappe.get_value(survey_user_doc.user_doctype, survey_user_doc.user_document, "frappe_user")

                if not workspace and responder_user_id:
                    # Find a workspace through membership
                    ws_row = frappe.get_all(
                        "Connectiam Workspace Member",
                        filters={"user": responder_user_id},
                        fields=["workspace"],
                        limit=1,
                    )
                    if ws_row:
                        workspace = ws_row[0].workspace

                if workspace:
                    # All workspace members -> filter by role membership (Manager or Coordinator)
                    members = frappe.get_all(
                        "Connectiam Workspace Member",
                        filters={"workspace": workspace},
                        fields=["user"],
                    )
                    for m in members:
                        user_id = getattr(m, "user", None)
                        if not user_id:
                            continue
                        has_role = frappe.get_all(
                            "Has Role",
                            filters={
                                "parent": user_id,
                                "role": ["in", ["Manager", "Coordinator"]],
                            },
                            fields=["name"],
                            limit=1,
                        )
                        if has_role:
                            recipients.add(user_id)
            if not recipients:
                return

            # Send DM to each recipient (create or reuse DM channel)
            from raven.api.raven_message import send_message
            from raven.api.raven_channel import create_direct_message_channel

            # Prepare message parts
            survey_title = getattr(survey_doc, "title", survey_doc.name)
            # Determine responder's display name from User doc
            responder_name = None
            try:
                if responder_user_id:
                    # Prefer cached values to avoid extra DB roundtrips
                    first_name = frappe.get_cached_value("User", responder_user_id, "first_name")
                    last_name = frappe.get_cached_value("User", responder_user_id, "last_name")
                    if first_name and last_name:
                        responder_name = f"{first_name} {last_name}"
                    elif first_name:
                        responder_name = first_name
                    else:
                        # Fallback to full_name if available, else the user id
                        full_name = frappe.get_cached_value("User", responder_user_id, "full_name")
                        responder_name = full_name or responder_user_id
            except Exception:
                responder_name = responder_user_id or None

            for user_id in recipients:
                try:
                    # set recipient language for translation of small chunks
                    r_lang = frappe.get_cached_value("User", user_id, "language")
                    if r_lang:
                        frappe.local.lang = r_lang
                    # Translate only fragments, keep numeric parts
                    header_t = _("⏰ Survey Alarm")
                    body_t = _("The survey '{0}' responded by '{1}' has triggered an alarm.").format(survey_title, responder_name)
                    details_t = _("Total value: {0} (threshold: {1})").format(v, t)
                    text = f"{header_t}: \n\n{body_t}\n{details_t}"

                    channel_result = create_direct_message_channel(user_id)
                    channel_id = channel_result if isinstance(channel_result, str) else channel_result.name
                    send_message(channel_id=channel_id, text=text)
                except Exception:
                    continue

            # mark as evaluated
            try:
                frappe.db.set_value("Survey_User", survey_user_doc.name, "alarm_evaluated", 1, update_modified=True)
                frappe.db.commit()
            except Exception:
                pass
        finally:
            try:
                frappe.set_user(current_user)
                frappe.local.lang = current_lang
            except Exception:
                pass
    except Exception as e:
        frappe.log_error(f"Error evaluating survey alarm for {getattr(survey_user_doc, 'name', '?')}: {str(e)}", "Survey Alarm Evaluation Error")


def schedule_evaluate_survey_alarms():
    """Enqueue background job to process finished surveys and notify alarms."""
    frappe.enqueue(
        'connectiam.api.survey_alarms.rqjob_evaluate_survey_alarms',
        queue='default',
        timeout=500,
        event='rqjob_evaluate_survey_alarms'
    )


def rqjob_evaluate_survey_alarms():
    # Find Survey_User with finished_date set, evaluation pending, and with a linked Survey that has alarms enabled
    candidates = frappe.get_all(
        'Survey_User',
        filters={
            'finished_date': ['is', 'set'],
            'alarm_evaluated': 0,
        },
        fields=['name']
    )
    
    for row in candidates:
        try:
            doc = frappe.get_doc('Survey_User', row.name)
            _evaluate_and_notify_alarm_for_survey_user(doc)
        except Exception as e:
            frappe.log_error(f"Error processing Survey_User {row.name}: {str(e)}", "Survey Alarm Scheduler Error")
            continue


