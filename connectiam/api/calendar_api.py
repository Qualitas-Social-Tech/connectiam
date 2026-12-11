import frappe
import json
from frappe import request
from datetime import datetime, timedelta, date, time
from frappe.utils import getdate, get_datetime
from itertools import starmap
from frappe import _
from frappe import translate

# ---------- Internal helpers (keep in sync with survey_scheduling_scheduler) ----------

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
        # default 09:00 if not specified
        t = time(9, 0, 0)
    return datetime.combine(d, t)


def _safe_date(year: int, month: int, day: int) -> date | None:
    """Return date if valid, otherwise None (e.g., Feb 30)."""
    try:
        return date(year, month, day)
    except Exception:
        return None


def _month_add(anchor: date, months: int) -> date | None:
    """Add months to an anchor date preserving day when possible, else None."""
    y = anchor.year + (anchor.month - 1 + months) // 12
    m = (anchor.month - 1 + months) % 12 + 1
    return _safe_date(y, m, anchor.day)


def _clamp_date_range(window_start: date, window_end: date, min_d: date | None, max_d: date | None) -> tuple[date, date] | None:
    """Intersect [window_start, window_end] with [min_d, max_d] (if provided)."""
    start = window_start if not min_d else max(window_start, min_d)
    end = window_end if not max_d else min(window_end, max_d)
    if start > end:
        return None
    return start, end


def _generate_occurrences_for_schedule(sched: frappe._dict, window_start: date, window_end: date) -> list[datetime]:
    """Generate occurrence datetimes for a Survey Scheduling within window [start, end]."""
    occurrences: list[datetime] = []

    # determine send time
    send_time = _get_time_from_field(sched.time_to_send)

    # one-off schedule
    if not sched.send_periodically:
        if not sched.start_date:
            return occurrences
        start_d: date = sched.start_date
        # respect repeat_till if set
        if sched.get("repeat_till") and isinstance(sched.repeat_till, date):
            if start_d > sched.repeat_till:
                return occurrences
        if window_start <= start_d <= window_end:
            occurrences.append(_combine_date_and_time(start_d, send_time))
        return occurrences

    # periodic schedule
    anchor_date: date | None = sched.start_date if isinstance(sched.start_date, date) else None
    repeat_on: str = (sched.repeat__on or "").strip()
    repeat_till: date | None = sched.repeat_till if isinstance(sched.get("repeat_till"), date) else None

    # compute effective window considering anchor and repeat_till
    clamped = _clamp_date_range(window_start, window_end, anchor_date, repeat_till)
    if not clamped:
        return occurrences
    eff_start, eff_end = clamped

    if repeat_on == "Daily":
        d = eff_start
        while d <= eff_end:
            occurrences.append(_combine_date_and_time(d, send_time))
            d = d + timedelta(days=1)
        return occurrences

    if repeat_on == "Weekly":
        # day flags in sched (Monday=0 ... Sunday=6)
        weekday_flags = {
            0: bool(sched.get("monday")),
            1: bool(sched.get("tuesday")),
            2: bool(sched.get("wednesday")),
            3: bool(sched.get("thursday")),
            4: bool(sched.get("friday")),
            5: bool(sched.get("saturday")),
            6: bool(sched.get("sunday")),
        }
        d = eff_start
        while d <= eff_end:
            if weekday_flags.get(d.weekday(), False):
                occurrences.append(_combine_date_and_time(d, send_time))
            d = d + timedelta(days=1)
        return occurrences

    if repeat_on == "Monthly":
        if not anchor_date:
            return occurrences
        # iterate months from first month that could fall within eff_start..eff_end
        # find k so that month_add(anchor, k) >= eff_start
        # approximate k using year/month diff
        months_diff_from_anchor_to_start = (eff_start.year - anchor_date.year) * 12 + (eff_start.month - anchor_date.month)
        k = max(0, months_diff_from_anchor_to_start)
        while True:
            cand = _month_add(anchor_date, k)
            if not cand:
                k += 1
                continue
            if cand > eff_end:
                break
            if cand >= eff_start and cand.day == anchor_date.day:
                occurrences.append(_combine_date_and_time(cand, send_time))
            k += 1
        return occurrences

    if repeat_on == "Trimestral":
        if not anchor_date:
            return occurrences
        months_diff_from_anchor_to_start = (eff_start.year - anchor_date.year) * 12 + (eff_start.month - anchor_date.month)
        # first k that is a multiple of 3 and >= computed diff
        k = months_diff_from_anchor_to_start + ((3 - (months_diff_from_anchor_to_start % 3)) % 3)
        if k < 0:
            k = 0
        while True:
            cand = _month_add(anchor_date, k)
            if not cand:
                k += 3
                continue
            if cand > eff_end:
                break
            if cand >= eff_start and cand.day == anchor_date.day:
                occurrences.append(_combine_date_and_time(cand, send_time))
            k += 3
        return occurrences

    if repeat_on == "Yearly":
        if not anchor_date:
            return occurrences
        year = max(eff_start.year, anchor_date.year)
        while year <= eff_end.year:
            cand = _safe_date(year, anchor_date.month, anchor_date.day)
            if cand and eff_start <= cand <= eff_end:
                occurrences.append(_combine_date_and_time(cand, send_time))
            year += 1
        return occurrences

    # Unknown pattern
    return occurrences


# New: recurrence expansion for Activity (uses Activity.activity_start/activity_end and Activity scheduling fields)
def _generate_occurrences_for_activity(act: frappe._dict, window_start: date, window_end: date) -> list[tuple[datetime, datetime | None]]:
    """Expand Activity into occurrences (start_dt, end_dt) within [window_start, window_end]."""
    occurrences: list[tuple[datetime, datetime | None]] = []

    if not act.activity_start:
        return occurrences

    anchor_dt: datetime = act.activity_start
    anchor_date: date = anchor_dt.date()
    end_dt: datetime | None = act.activity_end if act.get("activity_end") else None

    # Compute day span between start and end to carry over in repeated occurrences
    day_span = 0
    if end_dt:
        day_span = (end_dt.date() - anchor_date).days
        if day_span < 0:
            day_span = 0

    # Helper to add one occurrence for a given target date
    def add_occurrence(target: date):
        occ_start = datetime.combine(target, anchor_dt.time())
        occ_end: datetime | None = None
        if end_dt:
            end_date_for_occ = target + timedelta(days=day_span)
            occ_end = datetime.combine(end_date_for_occ, end_dt.time())
        occurrences.append((occ_start, occ_end))

    # Not repeating: include if overlaps the window
    if not act.get("repeat_activity"):
        single_start = anchor_date
        single_end = end_dt.date() if end_dt else anchor_date
        if not (single_end < window_start or single_start > window_end):
            add_occurrence(single_start)
        return occurrences

    # Repeating logic
    repeat_on: str = (act.get("repeat__on") or "").strip()
    repeat_till: date | None = act.get("repeat_till") if isinstance(act.get("repeat_till"), date) else None

    # Limits check
    def within_limits(target: date) -> bool:
        if target < anchor_date:
            return False
        if target < window_start or target > window_end:
            return False
        if repeat_till and target > repeat_till:
            return False
        if repeat_till and end_dt:
            end_date_for_occ = target + timedelta(days=day_span)
            if end_date_for_occ > repeat_till:
                return False
        return True

    if repeat_on == "Daily":
        d = max(window_start, anchor_date)
        while d <= window_end and (not repeat_till or d <= repeat_till):
            if within_limits(d):
                add_occurrence(d)
            d = d + timedelta(days=1)
        return occurrences

    if repeat_on == "Weekly":
        weekday_flags = {
            0: bool(act.get("monday")),
            1: bool(act.get("tuesday")),
            2: bool(act.get("wednesday")),
            3: bool(act.get("thursday")),
            4: bool(act.get("friday")),
            5: bool(act.get("saturday")),
            6: bool(act.get("sunday")),
        }
        d = max(window_start, anchor_date)
        while d <= window_end and (not repeat_till or d <= repeat_till):
            if weekday_flags.get(d.weekday(), False) and within_limits(d):
                add_occurrence(d)
            d = d + timedelta(days=1)
        return occurrences

    if repeat_on == "Monthly":
        # iterate month by month from first possible month >= window_start
        k = 0
        current = anchor_date
        while current < window_start:
            tmp = _month_add(anchor_date, k)
            if not tmp:
                k += 1
                continue
            current = tmp
            k += 1
        k -= 1 if k > 0 else 0
        while True:
            cand = _month_add(anchor_date, k)
            if not cand:
                k += 1
                continue
            if cand > window_end:
                break
            if within_limits(cand):
                add_occurrence(cand)
            k += 1
        return occurrences

    if repeat_on == "Trimestral":
        # step by 3 months from anchor
        k = 0
        current = anchor_date
        while current < window_start:
            tmp = _month_add(anchor_date, k)
            if not tmp:
                k += 3
                continue
            current = tmp
            k += 3
        k -= 3 if k > 0 else 0
        while True:
            cand = _month_add(anchor_date, k)
            if not cand:
                k += 3
                continue
            if cand > window_end:
                break
            if within_limits(cand):
                add_occurrence(cand)
            k += 3
        return occurrences

    if repeat_on == "Yearly":
        year = max(window_start.year, anchor_date.year)
        while year <= window_end.year:
            cand = _safe_date(year, anchor_date.month, anchor_date.day)
            if cand and within_limits(cand):
                add_occurrence(cand)
            year += 1
        return occurrences

    return occurrences

# New: recurrence expansion for Calendar Event
def _generate_occurrences_for_calendar_event(ev: frappe._dict, window_start: date, window_end: date) -> list[tuple[datetime, datetime | None]]:
    """Expand Calendar Event into occurrences (start_dt, end_dt) within [window_start, window_end]."""
    occurrences: list[tuple[datetime, datetime | None]] = []

    if not ev.starts_on:
        return occurrences

    anchor_dt: datetime = ev.starts_on
    anchor_date: date = anchor_dt.date()
    end_dt: datetime | None = ev.ends_on if ev.get("ends_on") else None

    # Compute day span between start and end to carry over in repeated occurrences
    day_span = 0
    if end_dt:
        day_span = (end_dt.date() - anchor_date).days
        if day_span < 0:
            day_span = 0

    # Helper to add one occurrence for a given target date
    def add_occurrence(target: date):
        occ_start = datetime.combine(target, anchor_dt.time())
        occ_end: datetime | None = None
        if end_dt:
            end_date_for_occ = target + timedelta(days=day_span)
            occ_end = datetime.combine(end_date_for_occ, end_dt.time())
        occurrences.append((occ_start, occ_end))

    # If not repeating, include if it intersects the window
    if not ev.get("repeat_this_event"):
        # Consider an event overlapping the window if any part falls inside
        single_start = anchor_date
        single_end = end_dt.date() if end_dt else anchor_date
        if not (single_end < window_start or single_start > window_end):
            add_occurrence(single_start)
        return occurrences

    # Repeating logic
    repeat_on: str = (ev.get("repeat_on") or "").strip()
    repeat_till: date | None = ev.get("repeat_till") if isinstance(ev.get("repeat_till"), date) else None

    # If provided, cap occurrences to repeat_till
    def within_limits(target: date) -> bool:
        if target < anchor_date:
            return False
        if target < window_start or target > window_end:
            return False
        if repeat_till and target > repeat_till:
            return False
        # If end date of occurrence exceeds repeat_till, exclude
        if repeat_till and end_dt:
            end_date_for_occ = target + timedelta(days=day_span)
            if end_date_for_occ > repeat_till:
                return False
        return True

    if repeat_on == "Daily":
        d = max(window_start, anchor_date)
        while d <= window_end and (not repeat_till or d <= repeat_till):
            if within_limits(d):
                add_occurrence(d)
            d = d + timedelta(days=1)
        return occurrences

    if repeat_on == "Weekly":
        weekday_flags = {
            0: bool(ev.get("monday")),
            1: bool(ev.get("tuesday")),
            2: bool(ev.get("wednesday")),
            3: bool(ev.get("thursday")),
            4: bool(ev.get("friday")),
            5: bool(ev.get("saturday")),
            6: bool(ev.get("sunday")),
        }
        d = max(window_start, anchor_date)
        while d <= window_end and (not repeat_till or d <= repeat_till):
            if weekday_flags.get(d.weekday(), False) and within_limits(d):
                add_occurrence(d)
            d = d + timedelta(days=1)
        return occurrences

    if repeat_on == "Monthly":
        # iterate month by month from first possible month >= window_start
        k = 0
        # find the first monthly candidate >= max(anchor_date, window_start)
        current = anchor_date
        while current < window_start:
            tmp = _month_add(anchor_date, k)
            if not tmp:
                k += 1
                continue
            current = tmp
            k += 1
        # now step by months
        # adjust k back by 1 because loop incremented it after setting current
        k -= 1 if k > 0 else 0
        while True:
            cand = _month_add(anchor_date, k)
            if not cand:
                k += 1
                continue
            if cand > window_end:
                break
            if within_limits(cand):
                add_occurrence(cand)
            k += 1
        return occurrences

    if repeat_on == "Yearly":
        year = max(window_start.year, anchor_date.year)
        while year <= window_end.year:
            cand = _safe_date(year, anchor_date.month, anchor_date.day)
            if cand and within_limits(cand):
                add_occurrence(cand)
            year += 1
        return occurrences

    # Unknown repeat type -> no extra occurrences
    return occurrences


@frappe.whitelist()
def get_beneficiary_calendar_events():

    # gets the language from the cookie/Accept-Language header
    translate.get_language()

    beneficiary = frappe.form_dict.get('beneficiary_id') or frappe.request.args.get('beneficiary_id')
    startdatestr = frappe.request.args.get('startdate')
    enddatestr = frappe.request.args.get('enddate')
    filters_str = frappe.form_dict.get('filters', '')

    startdate: datetime | None = None
    enddate: datetime | None = None

    if startdatestr:
        startdate = datetime.strptime(startdatestr, '%Y-%m-%d')
    if enddatestr:
        enddate = datetime.strptime(enddatestr, '%Y-%m-%d')

    # Fallback window if not provided (today to +30 days)
    if not startdate or not enddate:
        today = datetime.today().date()
        if not startdate:
            startdate = datetime.combine(today, time.min)
        if not enddate:
            enddate = datetime.combine(today + timedelta(days=30), time.max)

    active_filters = filters_str.split('-') if filters_str else ['activities', 'other']

    data: list[dict] = []

    # ---- Activities for this Beneficiary (with specific statuses) ----
    if 'activities' in active_filters:
        allowed_statuses = ['Accepted', 'Prescribed', 'Joined']
        participations = frappe.get_all(
            'Beneficiary_Activity',
            fields=['name', 'activity', 'status'],
            filters={
                'beneficiary': beneficiary,
                'status': ['in', allowed_statuses]
            },
        )
        if participations:
            activity_ids = [p.activity for p in participations if p.activity]
            if activity_ids:
                activities = frappe.get_list(
                    'Activity',
                    fields=[
                        'name', 'activity_title', 'activity_start', 'activity_end',
                        'repeat_activity', 'repeat__on', 'repeat_till',
                        'monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday'
                    ],
                    filters={'name': ['in', activity_ids]},
                )
                # index status by activity id for quick lookup (if multiple, prefer a stable order by allowed_statuses)
                status_by_activity: dict[str, str] = {}
                for p in participations:
                    if p.activity and p.status:
                        # do not overwrite if already set to a more "final" status
                        prev = status_by_activity.get(p.activity)
                        if not prev or allowed_statuses.index(p.status) > allowed_statuses.index(prev):
                            status_by_activity[p.activity] = p.status

                window_start = startdate.date()
                window_end = enddate.date()
                for activity in activities:
                    occs = _generate_occurrences_for_activity(activity, window_start, window_end)
                    if not occs:
                        continue
                    st = status_by_activity.get(activity.name, 'Accepted')
                    for occ_start, occ_end in occs:
                        occ_id_suffix = occ_start.strftime('%Y%m%d%H%M')
                        data.append({
                            'className': ['Activity'],
                            'id': f"activity_{activity.name}_{occ_id_suffix}",
                            'title': activity.activity_title or activity.name,
                            'start': occ_start.isoformat(),
                            'end': occ_end.isoformat() if occ_end else None,
                            'allDay': False,
                            'backgroundColor': 'purple',
                            'color': 'purple',
                            'activity_id': activity.name,
                            'activity_title': activity.activity_title,
                            'activity_url': f'/app/activity/{activity.name}',
                            'doctype': _('Activity'),
                            'status': {
                                'name': st,
                                'display_name': _(st),
                            },
                        })

    # ---- Calendar Events for this Beneficiary ----
    if 'events' in active_filters:
        event_doctype_name = 'Calendar Event'
        events = frappe.get_list(
            event_doctype_name,
            fields=[
                'name', 'subject', 'starts_on', 'ends_on', 'all_day', 'status',
                'repeat_this_event', 'repeat_on', 'repeat_till',
                'monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday'
            ],
            filters={'beneficiary': beneficiary},
        )
        window_start = startdate.date()
        window_end = enddate.date()
        for ev in events:
            occs = _generate_occurrences_for_calendar_event(ev, window_start, window_end)
            for occ_start, occ_end in occs:
                is_all_day = bool(ev.get('all_day'))
                data.append({
                    'className': ['Event'],
                    'id': f"event_{ev.name}",
                    'title': ev.subject or ev.name,
                    'start': (occ_start.date().isoformat() if is_all_day else occ_start.isoformat()),
                    'end': (None if is_all_day else (occ_end.isoformat() if occ_end else None)),
                    'allDay': is_all_day,
                    'backgroundColor': '#4CAF50',
                    'color': '#4CAF50',
                    'event_id': ev.name,
                    'event_subject': ev.subject,
                    'doctype': _('Event'),
                    'event_url': f'/app/calendar-event/{ev.name}',
                    'status': {
                        'name': ev.status or 'Open',
                        'display_name': _(ev.status or 'Open')
                    }
                })

    # ---- Scheduled Surveys targeted to Beneficiary ----
    if 'surveys' in active_filters:
        schedule_doctype_name = 'Survey Scheduling'
        # Resolve beneficiary workspace to scope schedules
        beneficiary_workspace = frappe.get_value('Beneficiary', beneficiary, 'workspace') if beneficiary else None
        schedules = frappe.get_list(
            schedule_doctype_name,
            fields=[
                'name', 'survey', 'start_date', 'time_to_send', 'send_periodically', 'target', 'workspace',
                'repeat__on', 'repeat_till', 'monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday'
            ],
            filters={
                'target': ['in', ['Beneficiaries', 'Both']],
                **({'workspace': beneficiary_workspace} if beneficiary_workspace else {})
            },
        )

        window_start = startdate.date()
        window_end = enddate.date()

        for sched in schedules:
            survey_title = frappe.get_value('Survey', sched.survey, 'title') if sched.survey else None
            occurrences = _generate_occurrences_for_schedule(sched, window_start, window_end)
            if not occurrences:
                continue
            is_all_day = _get_time_from_field(sched.time_to_send) is None
            for occ_dt in occurrences:
                occ_id_suffix = occ_dt.strftime('%Y%m%d%H%M')
                data.append({
                    'className': [schedule_doctype_name],
                    'id': f"survey_sched_{sched.name}_{occ_id_suffix}",
                    'title': survey_title or sched.name,
                    'start': occ_dt.date().isoformat() if is_all_day else occ_dt.isoformat(),
                    'end': None,
                    'allDay': is_all_day,
                    'backgroundColor': 'blue',
                    'color': 'blue',
                    'survey_scheduling_id': sched.name,
                    'survey_id': sched.survey,
                    'survey_title': survey_title,
                    'survey_launch_at': occ_dt.isoformat(),
                    'doctype': _(schedule_doctype_name),
                    'survey_scheduling_url': f'/app/survey-scheduling/{sched.name}',
                    'status': {
                        'name': 'Scheduled' if sched.send_periodically else 'Active',
                        'display_name': _('Scheduled') if sched.send_periodically else _('Active'),
                    },
                    'target': sched.target,
                })

    return data

@frappe.whitelist()
def get_current_beneficiary_calendar_events():
    """Get calendar events for the current logged-in user's beneficiary."""
    # Get the current user from session
    current_user = frappe.session.user
    
    # Find the beneficiary associated with this user
    beneficiary = frappe.get_value('Beneficiary', {'frappe_user': current_user}, 'name')
    
    if not beneficiary:
        frappe.throw(_("No beneficiary found for the current user"), frappe.DoesNotExistError)
    
    # Set the beneficiary_id in form_dict for the existing function
    original_beneficiary = frappe.form_dict.get('beneficiary_id')
    frappe.form_dict['beneficiary_id'] = beneficiary
    
    try:
        # Call the existing function with the found beneficiary
        result = get_beneficiary_calendar_events()
        return result
    finally:
        # Restore original beneficiary_id if it existed
        if original_beneficiary is not None:
            frappe.form_dict['beneficiary_id'] = original_beneficiary
        elif 'beneficiary_id' in frappe.form_dict:
            del frappe.form_dict['beneficiary_id']

@frappe.whitelist()
def get_all_calendar_events():
    """Get all calendar events without filtering by beneficiary, including survey schedule launches."""
    # gets the language from the cookie/Accept-Language header
    translate.get_language()

    startdatestr = frappe.form_dict.get('startdate')
    enddatestr = frappe.form_dict.get('enddate')
    filters_str = frappe.form_dict.get('filters', '')

    startdate: datetime | None = None
    enddate: datetime | None = None

    if startdatestr:
        startdate = datetime.strptime(startdatestr, '%Y-%m-%d')
    if enddatestr:
        enddate = datetime.strptime(enddatestr, '%Y-%m-%d')

    # Fallback window if not provided (today to +30 days)
    if not startdate or not enddate:
        today = datetime.today().date()
        if not startdate:
            startdate = datetime.combine(today, time.min)
        if not enddate:
            enddate = datetime.combine(today + timedelta(days=30), time.max)

    # Parse filters
    active_filters = filters_str.split('-') if filters_str else ['activities', 'events', 'surveys', 'other']

    data: list[dict] = []

    # Activities
    if 'activities' in active_filters:
        doctype_name = 'Activity'
        activities = frappe.get_list(doctype_name, fields=[
            'name', 'activity_title', 'activity_start', 'activity_end',
            'repeat_activity', 'repeat__on', 'repeat_till',
            'monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday'
        ], filters=None)
        window_start = startdate.date()
        window_end = enddate.date()
        for activity in activities:
            occs = _generate_occurrences_for_activity(activity, window_start, window_end)
            for occ_start, occ_end in occs:
                occ_id_suffix = occ_start.strftime('%Y%m%d%H%M')
                data.append({
                    'className': [doctype_name],
                    'id': f"activity_{activity.name}_{occ_id_suffix}",
                    'title': activity.activity_title or activity.name,
                    'start': occ_start.isoformat(),
                    'end': occ_end.isoformat() if occ_end else None,
                    'allDay': False,
                    'backgroundColor': 'purple',
                    'color': 'purple',
                    'activity_id': activity.name,
                    'activity_title': activity.activity_title,
                    'doctype': _(doctype_name),
                    'activity_url': f'/app/activity/{activity.name}',
                    'status': {
                        'name': 'Open',
                        'display_name': _('Open')
                    }
                })

    # Events
    if 'events' in active_filters:
        event_doctype_name = 'Calendar Event'
        events = frappe.get_list(
            event_doctype_name,
            fields=[
                'name', 'subject', 'starts_on', 'ends_on', 'all_day', 'status',
                'repeat_this_event', 'repeat_on', 'repeat_till',
                'monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday'
            ],
            filters=None,
        )

        window_start = startdate.date()
        window_end = enddate.date()

        for ev in events:
            # Expand occurrences
            occs = _generate_occurrences_for_calendar_event(ev, window_start, window_end)
            for occ_start, occ_end in occs:
                # Build payload keeping UI label as "Event"
                is_all_day = bool(ev.get('all_day'))
                data.append({
                    'className': ['Event'],
                    'id': f"event_{ev.name}",
                    'title': ev.subject or ev.name,
                    'start': (occ_start.date().isoformat() if is_all_day else occ_start.isoformat()),
                    'end': (None if is_all_day else (occ_end.isoformat() if occ_end else None)),
                    'allDay': is_all_day,
                    'backgroundColor': '#4CAF50',
                    'event_id': ev.name,
                    'event_subject': ev.subject,
                    'doctype': _('Event'),
                    'event_url': f'/app/calendar-event/{ev.name}',
                    'status': {
                        'name': ev.status or 'Open',
                        'display_name': _(ev.status or 'Open')
                    }
                })

    # Scheduled Surveys (one event per launch)
    if 'surveys' in active_filters:
        schedule_doctype_name = 'Survey Scheduling'
        schedules = frappe.get_list(
            schedule_doctype_name,
            fields=[
                'name', 'survey', 'start_date', 'time_to_send', 'send_periodically', 'target',
                'repeat__on', 'repeat_till', 'monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday'
            ],
            filters=None,
        )

        window_start = startdate.date()
        window_end = enddate.date()

        for sched in schedules:
            # get survey title once per schedule
            survey_title = frappe.get_value('Survey', sched.survey, 'title') if sched.survey else None

            occurrences = _generate_occurrences_for_schedule(sched, window_start, window_end)
            if not occurrences:
                continue

            # whether this is all-day (no explicit time)
            is_all_day = _get_time_from_field(sched.time_to_send) is None

            for occ_dt in occurrences:
                occ_id_suffix = occ_dt.strftime('%Y%m%d%H%M')
                data.append({
                    'className': [schedule_doctype_name],
                    'id': f"survey_sched_{sched.name}_{occ_id_suffix}",
                    'title': survey_title or sched.name,
                    'start': occ_dt.date().isoformat() if is_all_day else occ_dt.isoformat(),
                    'end': None,
                    'allDay': is_all_day,
                    'backgroundColor': 'blue',
                    'survey_scheduling_id': sched.name,
                    'survey_id': sched.survey,
                    'survey_title': survey_title,
                    'survey_launch_at': occ_dt.isoformat(),
                    'doctype': _(schedule_doctype_name),
                    'survey_scheduling_url': f'/app/survey-scheduling/{sched.name}',
                    'status': {
                        'name': 'Scheduled' if sched.send_periodically else 'Active',
                        'display_name': _('Scheduled') if sched.send_periodically else _('Active')
                    },
                    'target': sched.target,
                })

    return data