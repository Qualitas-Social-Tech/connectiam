import math
from datetime import datetime, date, time, timedelta
from typing import Iterable, List, Tuple, Dict, Set

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import now_datetime, get_datetime



WINDOW_SECONDS = 3600*1 # execution window to consider a schedule due
CHUNK_SIZE = 500  # batch size for IN queries and inserts

# hooks.py will enqueue this job
def scheduled_process_survey_scheduling():
    """Entry point for hooks. Enqueue the heavy job to avoid blocking the scheduler worker."""
    frappe.enqueue(
        "connectiam.api.survey_scheduling_scheduler.rqjob_process_survey_scheduling",
        queue="default",
        timeout=900,
        #job_name="rqjob_process_survey_scheduling",
        event="rqjob_process_survey_scheduling",
    )


def rqjob_process_survey_scheduling():
    """Scan Survey Scheduling docs and create Survey_User assignments as due.

    Efficient deduplication: one assignment per user per survey per day (day alignment).
    """

    now = now_datetime()
    try:
        schedules = _load_schedules_minimal()
        for sched in schedules:
            try:
                # Skip if already processed today (date-based guard)
                last_run_date = getattr(sched, "last_run_date", None)
                if isinstance(last_run_date, date) and last_run_date == now.date():
                    continue

                # Only run when schedule is due now (within window)
                if not _is_schedule_due_now(sched, now):
                    continue

                # Resolve targets once per schedule
                targets: List[Tuple[str, str]] = _resolve_targets(sched)
                if not targets:
                    continue

                # Compute assignment timestamp for this run
                assignment_dt = _get_assignment_datetime_for_run(sched, now)
                period_start = datetime.combine(assignment_dt.date(), time.min)
                period_end = datetime.combine(assignment_dt.date(), time.max)

                _create_survey_users_if_missing(
                    schedule=sched,
                    targets=targets,
                    assignment_dt=assignment_dt,
                    period_start=period_start,
                    period_end=period_end,
                )

                # Mark schedule as run today
                try:
                    frappe.db.set_value("Survey Scheduling", sched.name, "last_run_date", now.date())
                    frappe.db.commit()
                except Exception:
                    frappe.log_error(
                        title="Survey Scheduling last_run_date update failed",
                        message=frappe.get_traceback(),
                    )
            except Exception:
                frappe.log_error(
                    title="Survey Scheduling processing error",
                    message=frappe.get_traceback(),
                )
                continue
    except Exception:
        frappe.log_error(
            title="Survey Scheduling job fatal error",
            message=frappe.get_traceback(),
        )


# ---------- Core helpers ----------


def _load_schedules_minimal() -> List[frappe._dict]:
    """Return a list of schedule dicts with only the needed fields."""
    fields = [
        "name",
        "workspace",
        "survey",
        "target_type",
        "target_role",
        "target_community",
        "target_beneficiary",
        "send_periodically",
        "start_date",
        "time_to_send",
        "repeat__on",
        "repeat_till",
        "last_run_date",
        "monday",
        "tuesday",
        "wednesday",
        "thursday",
        "friday",
        "saturday",
        "sunday",
    ]

    return frappe.get_all("Survey Scheduling", fields=fields, filters=None, limit=None)


def _get_time_from_field(time_val) -> time | None:
    """Normalize Frappe Time field to datetime.time.

    time_val may be a datetime.time, a timedelta since midnight, or a string.
    """
    if not time_val:
        return None

    if isinstance(time_val, time):
        return time_val

    if isinstance(time_val, timedelta):
        total_seconds = int(time_val.total_seconds())
        hours = total_seconds // 3600
        minutes = (total_seconds % 3600) // 60
        seconds = total_seconds % 60
        return time(hour=hours % 24, minute=minutes, second=seconds)

    if isinstance(time_val, str):
        # expect HH:MM[:SS]
        try:
            parts = [int(p) for p in time_val.split(":")]
            while len(parts) < 3:
                parts.append(0)
            return time(parts[0] % 24, parts[1] % 60, parts[2] % 60)
        except Exception:
            return None

    return None


def _combine_date_and_time(d: date, t: time | None) -> datetime:
    if t is None:
        # fallback default 09:00 if not specified
        t = time(9, 0, 0)
    return datetime.combine(d, t)


def _is_schedule_due_now(sched: frappe._dict, now: datetime) -> bool:
    """Return True if sched should run at this moment (within WINDOW_SECONDS)."""
    # Guard rails
    if not sched.survey or not sched.workspace or not sched.target_type:
        return False

    # Respect repeat_till
    if sched.repeat_till and isinstance(sched.repeat_till, date):
        if now.date() > sched.repeat_till:
            return False

    # Determine anchor and time
    t = _get_time_from_field(sched.time_to_send)

    if not sched.send_periodically:
        # One-off run: require start_date
        if not sched.start_date:
            return False
        scheduled_dt = _combine_date_and_time(sched.start_date, t)
        return _within_window(now, scheduled_dt)

    # Periodic
    anchor_date: date | None = sched.start_date if isinstance(sched.start_date, date) else None
    period = (sched.repeat__on or "").strip()

    # if anchor provided, don't run before it
    if anchor_date and now.date() < anchor_date:
        return False

    # Evaluate per period type
    if period == "Daily":
        scheduled_dt = _combine_date_and_time(now.date(), t)
        return _within_window(now, scheduled_dt)

    if period == "Weekly":
        # Check weekday flag
        weekday = now.weekday()  # Monday=0
        weekday_ok = (
            (weekday == 0 and (sched.monday or 0))
            or (weekday == 1 and (sched.tuesday or 0))
            or (weekday == 2 and (sched.wednesday or 0))
            or (weekday == 3 and (sched.thursday or 0))
            or (weekday == 4 and (sched.friday or 0))
            or (weekday == 5 and (sched.saturday or 0))
            or (weekday == 6 and (sched.sunday or 0))
        )
        if not weekday_ok:
            return False
        scheduled_dt = _combine_date_and_time(now.date(), t)
        # If anchor is provided and in the future weekday sequence, simply ensure today >= anchor
        return _within_window(now, scheduled_dt)

    if period == "Monthly":
        if not anchor_date:
            return False
        if now.day != anchor_date.day:
            return False
        scheduled_dt = _combine_date_and_time(now.date(), t)
        months_diff = (now.year - anchor_date.year) * 12 + (now.month - anchor_date.month)
        if months_diff < 0:
            return False
        return _within_window(now, scheduled_dt)

    if period == "Trimestral":
        if not anchor_date:
            return False
        if now.day != anchor_date.day:
            return False
        months_diff = (now.year - anchor_date.year) * 12 + (now.month - anchor_date.month)
        if months_diff < 0 or months_diff % 3 != 0:
            return False
        scheduled_dt = _combine_date_and_time(now.date(), t)
        return _within_window(now, scheduled_dt)

    if period == "Yearly":
        if not anchor_date:
            return False
        if now.month != anchor_date.month or now.day != anchor_date.day:
            return False
        scheduled_dt = _combine_date_and_time(now.date(), t)
        years_diff = now.year - anchor_date.year
        if years_diff < 0:
            return False
        return _within_window(now, scheduled_dt)

    # Unknown period type
    return False


def _within_window(now: datetime, scheduled_dt: datetime) -> bool:
    delta = abs((now - scheduled_dt).total_seconds())
    return 0 <= (now - scheduled_dt).total_seconds() <= WINDOW_SECONDS


def _get_assignment_datetime_for_run(sched: frappe._dict, now: datetime) -> datetime | None:
    """Return the timestamp to set on Survey_User.date_assigned for this run."""
    t = _get_time_from_field(sched.time_to_send)
    if not sched.send_periodically:
        return _combine_date_and_time(sched.start_date, t)
    # Periodic: use today's date
    return _combine_date_and_time(now.date(), t)


def _generate_occurrences_between(sched: frappe._dict, start_dt: datetime, end_dt: datetime) -> List[datetime]:
    """Return occurrence datetimes in the (start_dt, end_dt] window for the given schedule."""
    results: List[datetime] = []

    # Guard rails
    if not sched.survey or not sched.workspace or not sched.target_type:
        return results

    # Limits and anchors
    anchor_date: date | None = sched.start_date if isinstance(getattr(sched, "start_date", None), date) else None
    upper_date_limit: date | None = sched.repeat_till if isinstance(getattr(sched, "repeat_till", None), date) else None
    send_time = _get_time_from_field(getattr(sched, "time_to_send", None))

    # Non-periodic: single occurrence at start_date + time
    if not getattr(sched, "send_periodically", False):
        if not anchor_date:
            return results
        scheduled_dt = _combine_date_and_time(anchor_date, send_time)
        if start_dt < scheduled_dt <= end_dt:
            results.append(scheduled_dt)
        return results

    # Periodic: iterate per day in window
    period = (getattr(sched, "repeat__on", "") or "").strip()
    if not period:
        return results

    # Determine iteration bounds
    cur_day = max(start_dt.date(), anchor_date) if anchor_date else start_dt.date()
    last_day = end_dt.date()
    if upper_date_limit and last_day > upper_date_limit:
        last_day = upper_date_limit
    if cur_day > last_day:
        return results

    while cur_day <= last_day:
        # Respect anchor_date lower bound
        if anchor_date and cur_day < anchor_date:
            cur_day = cur_day + timedelta(days=1)
            continue

        occurs = False
        if period == "Daily":
            occurs = True
        elif period == "Weekly":
            weekday = cur_day.weekday()  # Monday=0
            occurs = (
                (weekday == 0 and (sched.monday or 0))
                or (weekday == 1 and (sched.tuesday or 0))
                or (weekday == 2 and (sched.wednesday or 0))
                or (weekday == 3 and (sched.thursday or 0))
                or (weekday == 4 and (sched.friday or 0))
                or (weekday == 5 and (sched.saturday or 0))
                or (weekday == 6 and (sched.sunday or 0))
            )
        elif period == "Monthly":
            if anchor_date:
                occurs = (cur_day.day == anchor_date.day)
        elif period == "Trimestral":
            if anchor_date:
                months_diff = (cur_day.year - anchor_date.year) * 12 + (cur_day.month - anchor_date.month)
                occurs = (cur_day.day == anchor_date.day) and (months_diff >= 0 and months_diff % 3 == 0)
        elif period == "Yearly":
            if anchor_date:
                occurs = (cur_day.month == anchor_date.month and cur_day.day == anchor_date.day)
        else:
            occurs = False

        if occurs:
            occurrence_dt = _combine_date_and_time(cur_day, send_time)
            if start_dt < occurrence_dt <= end_dt:
                results.append(occurrence_dt)

        cur_day = cur_day + timedelta(days=1)

    return results

def _resolve_targets(sched: frappe._dict) -> List[Tuple[str, str]]:
    """Return list of (user_doctype, user_document_name) tuples based on target type.

    For target_type == "Role", we target Frappe Users directly based on role
    membership within the workspace. We return tuples with user_doctype == "User"
    and user_document_name == the Frappe User name.
    """
    targets: List[Tuple[str, str]] = []
    mode = (sched.target_type or "").strip()

    if mode == "Role":
        if not sched.target_role:
            return []
        # users with role in this workspace
        workspace_users = frappe.get_all(
            "Connectiam Workspace Member", filters={"workspace": sched.workspace}, pluck="user"
        )
        role_users = frappe.get_all("Has Role", filters={"role": sched.target_role, "parenttype": "User"}, pluck="parent")
        user_ids = list(set(workspace_users).intersection(set(role_users)))

        # New behavior: assign to Frappe Users directly
        targets.extend(("User", u) for u in user_ids)

    elif mode == "Community":
        if not sched.target_community:
            return []
        # beneficiaries linked to community
        beneficiary_names = frappe.get_all(
            "Child Beneficiary - Community", filters={"parent": sched.target_community}, pluck="beneficiary"
        )
        if beneficiary_names:
            targets.extend(("Beneficiary", b) for b in beneficiary_names)

    elif mode == "Beneficiary":
        if not sched.target_beneficiary:
            return []
        targets.append(("Beneficiary", sched.target_beneficiary))

    return targets


def _create_survey_users_if_missing(
    schedule: frappe._dict,
    targets: List[Tuple[str, str]],
    assignment_dt: datetime,
    period_start: datetime,
    period_end: datetime,
):
    """Create Survey_User rows for targets that don't already have an assignment today."""
    if not targets:
        return

    # Process per user_doctype to simplify querying
    targets_by_doctype: Dict[str, List[str]] = {}
    for user_doctype, user_document in targets:
        targets_by_doctype.setdefault(user_doctype, []).append(user_document)

    for user_doctype, user_docs in targets_by_doctype.items():
        # Deduplicate to avoid unnecessary queries
        unique_user_docs = list(sorted(set(user_docs)))

        for i in range(0, len(unique_user_docs), CHUNK_SIZE):
            chunk = unique_user_docs[i : i + CHUNK_SIZE]

            # Fetch existing assignments for this run (by schedule + exact assignment timestamp)
            existing = frappe.get_all(
                "Survey_User",
                fields=["user_document"],
                filters=[
                    ["Survey_User", "user_doctype", "=", user_doctype],
                    ["Survey_User", "user_document", "in", chunk],
                    ["Survey_User", "survey", "=", schedule.survey],
                    ["Survey_User", "scheduled_by", "=", schedule.name],
                    ["Survey_User", "date_assigned", "=", assignment_dt],
                ],
                limit=None,
            )
            existing_docs: Set[str] = {row.user_document for row in existing}

            to_create_docs = [ud for ud in chunk if ud not in existing_docs]
            if not to_create_docs:
                continue

            # Build Document objects for bulk insert (no hooks for performance)
            docs: List[Document] = []
            for user_document in to_create_docs:
                doc = frappe.new_doc("Survey_User")
                if user_doctype == "User":
                    # Role-based scheduling: assign directly to the Frappe User via user_doctype/user_document
                    doc.user_doctype = "User"
                    doc.user_document = user_document
                else:
                    doc.user_doctype = user_doctype
                    doc.user_document = user_document
                doc.survey = schedule.survey
                doc.workspace = schedule.workspace
                doc.date_assigned = assignment_dt
                doc.scheduled_by = schedule.name
                if user_doctype == "Beneficiary":
                    doc.beneficiary = user_document
                docs.append(doc)

            # Insert using Frappe SDK to ensure naming, hooks, and validations run
            for doc in docs:
                try:
                    doc.insert(ignore_permissions=True)
                except Exception:
                    frappe.log_error(
                        title="Survey_User insert failed",
                        message=frappe.get_traceback(),
                    )
                    continue

            frappe.db.commit() 