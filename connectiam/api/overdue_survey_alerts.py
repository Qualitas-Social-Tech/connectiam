import frappe
from frappe.utils import now_datetime, add_to_date
from frappe import _


def _get_overdue_beneficiary_survey_users(minutes: int = 4320) -> list[dict]:
    """Return Survey_User dicts that are:
    - assigned to a Beneficiary
    - not finished (finished_date is null)
    - older than given minutes since date_assigned
    """
    cutoff = add_to_date(now_datetime(), minutes=-abs(int(minutes)))
    # Use SQL for efficiency and to avoid loading full docs unnecessarily
    rows = frappe.db.sql(
        """
        select su.name, su.user_document as beneficiary, su.survey, su.date_assigned
        from `tabSurvey_User` su
        where su.user_doctype = 'Beneficiary'
          and (su.finished_date is null or su.finished_date = '')
          and (su.overdue_alert_sent is null or su.overdue_alert_sent = 0)
          and su.date_assigned <= %s
        """,
        (cutoff,),
        as_dict=True,
    )
    return rows or []


def _get_beneficiary_display_name(beneficiary_name: str) -> str:
    try:
        nickname = frappe.db.get_value("Beneficiary", beneficiary_name, "nickname")
        return nickname or beneficiary_name
    except Exception:
        return beneficiary_name


def _get_survey_title(survey_name: str) -> str:
    try:
        title = frappe.db.get_value("Survey", survey_name, ["title", "survey_name"], as_dict=True)
        if isinstance(title, dict):
            return title.get("title") or title.get("survey_name") or survey_name
        return title or survey_name
    except Exception:
        return survey_name


def _get_referent_user_ids_for_beneficiary(beneficiary_name: str) -> list[str]:
    """Find referent Users (frappe_user) linked to the communities that include this beneficiary.
    Communities store referents in child table `Child Referent - Community` with field `user` (User ID).
    Beneficiaries are in `Child Beneficiary - Community` with field `beneficiary` (Beneficiary Doc name).
    """
    try:
        community_names = frappe.get_all(
            "Child Beneficiary - Community",
            filters={"beneficiary": beneficiary_name},
            pluck="parent",
        )
        if not community_names:
            return []
        referent_users = set()
        for community in community_names:
            users = frappe.get_all(
                "Child Referent - Community",
                filters={"parent": community},
                pluck="user",
            )
            for u in users or []:
                if u:
                    referent_users.add(u)
        # Filter to valid Users
        return [u for u in referent_users if frappe.db.exists("User", u)]
    except Exception:
        return []


def _ensure_raven_user(user_id: str) -> bool:
    try:
        # Do not auto-grant roles; just check if a Raven User exists
        return bool(frappe.db.exists("Raven User", user_id))
    except Exception:
        return False


def _send_overdue_alert_dm(user_id: str, beneficiary_name: str, survey_name: str, answered: int, total: int) -> bool:
    """Compose and send the overdue alert DM as the bot, using the recipient's language.
    Returns True if a send attempt was made, False otherwise.
    """
    bot_user = frappe.db.get_single_value("Connectiam Global Settings", "bot_user")
    if not bot_user:
        return False
    # Skip users who are not Raven-enabled
    if not _ensure_raven_user(user_id):
        return False

    current_user = frappe.session.user
    current_lang = getattr(frappe.local, "lang", None)
    try:
        # Switch to recipient language for correct translation of message parts
        try:
            target_lang = frappe.get_cached_value("User", user_id, "language")
            if target_lang:
                frappe.local.lang = target_lang
        except Exception:
            pass

        # Build localized message AFTER setting language
        text = _compose_alert_text(beneficiary_name, survey_name, answered, total)

        # Impersonate the bot user and send DM
        frappe.set_user(bot_user)
        from raven.api.raven_channel import create_direct_message_channel
        from raven.api.raven_message import send_message
        channel_result = create_direct_message_channel(user_id)
        channel_id = channel_result if isinstance(channel_result, str) else channel_result.name
        send_message(channel_id=channel_id, text=text)
        return True
    except Exception:
        return False
    finally:
        # Restore context
        frappe.set_user(current_user)
        if current_lang is not None:
            frappe.local.lang = current_lang


def _compose_alert_text(beneficiary_name: str, survey_name: str, answered: int, total: int) -> str:
    beneficiary_display = _get_beneficiary_display_name(beneficiary_name)
    survey_title = _get_survey_title(survey_name)

    # Piecewise localization similar to beneficiary_activity flows
    header_line = _("⏰ Pending survey alert")
    line_1 = (
        _("The beneficiary")
        + f" {beneficiary_display} "
        + _("has not finished answering the survey")
        + f' "{survey_title}".'
    )
    line_2 = _("It has been 3 days since it was assigned.")
    line_3 = _("Progress") + f": {answered}/{total} " + _("questions answered") + "."

    return f"{header_line}\n{line_1}\n{line_2}\n{line_3}"


def process_overdue_surveys_for_referents(test_minutes: int = 4320) -> None:
    """Scheduled task entrypoint. Surveys older than `test_minutes` (default 3 days = 4320 minutes)."""
    overdue = _get_overdue_beneficiary_survey_users(minutes=test_minutes)
    if not overdue:
        return

    for su in overdue:
        try:
            # Ensure referenced docs still exist before any further processing
            if not frappe.db.exists("Survey_User", su["name"]):
                continue
            beneficiary_name = su.get("beneficiary")
            survey_name = su.get("survey")
            if not beneficiary_name or not frappe.db.exists("Beneficiary", beneficiary_name):
                continue
            if not survey_name or not frappe.db.exists("Survey", survey_name):
                continue

            survey_user_doc = frappe.get_doc("Survey_User", su["name"])
            answered = survey_user_doc.get_answered_questions_count() if hasattr(survey_user_doc, "get_answered_questions_count") else 0
            total = survey_user_doc.get_total_questions_count() if hasattr(survey_user_doc, "get_total_questions_count") else 0
            # Find referent user IDs for all beneficiary communities and send alert
            referent_users = _get_referent_user_ids_for_beneficiary(su["beneficiary"]) or []
            notified_any = False
            for user_id in referent_users:
                try:
                    if _send_overdue_alert_dm(user_id, su["beneficiary"], su["survey"], answered, total):
                        notified_any = True
                except Exception:
                    # Skip failures for individual referents and continue with others
                    continue

            # Mark this Survey_User so we don't notify again
            if notified_any:
                try:
                    frappe.db.set_value("Survey_User", su["name"], "overdue_alert_sent", 1)
                    frappe.db.commit()
                except Exception:
                    pass
        except Exception:
            # Best-effort; don't fail the whole job
            continue


