# Copyright (c) 2025, QualitasSocialTech and contributors
# Copyright (c) 2018, Frappe Technologies Pvt. Ltd. and Contributors
# License: MIT

import json
from datetime import date, datetime

import frappe
from frappe import _
from frappe.contacts.doctype.contact.contact import get_default_contact
from frappe.desk.doctype.notification_settings.notification_settings import (
    is_email_notifications_enabled_for_type,
)
from frappe.desk.reportview import get_filters_cond
from frappe.model.document import Document
from frappe.utils import (
    add_days,
    add_months,
    add_years,
    format_datetime,
    get_fullname,
    getdate,
    month_diff,
    now_datetime,
    nowdate,
)
from frappe.utils.user import get_enabled_system_users

weekdays = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
communication_mapping = {
    "": "Event",
    "Event": "Event",
    "Meeting": "Meeting",
    "Call": "Phone",
    "Sent/Received Email": "Email",
    "Other": "Other",
}

from typing import TYPE_CHECKING, TypeAlias

if TYPE_CHECKING:
    from frappe.core.doctype.communication.communication import Communication


class CalendarEvent(Document):
    # begin: adapted types from Frappe Event
    from typing import TYPE_CHECKING

    if TYPE_CHECKING:
        from frappe.desk.doctype.event_participants.event_participants import EventParticipants
        from frappe.types import DF

        add_video_conferencing: DF.Check
        all_day: DF.Check
        color: DF.Color | None
        description: DF.TextEditor | None
        ends_on: DF.Datetime | None
        event_category: DF.Literal["Event", "Meeting", "Call", "Sent/Received Email", "Other"]
        event_participants: DF.Table[EventParticipants]
        event_type: DF.Literal["Private", "Public"]
        friday: DF.Check
        google_calendar: DF.Link | None
        google_calendar_event_id: DF.Data | None
        google_calendar_id: DF.Data | None
        google_meet_link: DF.Data | None
        monday: DF.Check
        pulled_from_google_calendar: DF.Check
        repeat_on: DF.Literal["", "Daily", "Weekly", "Monthly", "Yearly"]
        repeat_this_event: DF.Check
        repeat_till: DF.Date | None
        saturday: DF.Check
        send_reminder: DF.Check
        sender: DF.Data | None
        starts_on: DF.Datetime
        status: DF.Literal["Open", "Completed", "Closed", "Cancelled"]
        subject: DF.SmallText
        sunday: DF.Check
        sync_with_google_calendar: DF.Check
        thursday: DF.Check
        tuesday: DF.Check
        wednesday: DF.Check
    # end: types

    def before_insert(self):
        # Set workspace to the current user's workspace, like Survey does
        logged_user = frappe.session.user
        workspace_member = frappe.get_all(
            "Connectiam Workspace Member",
            filters={"user": logged_user},
            fields=["workspace"],
            ignore_permissions=True,
        )
        if not workspace_member:
            frappe.throw(_("You don't belong to any workspace. Cannot create this document."))
        self.workspace = workspace_member[0].workspace

    def validate(self):
        if not self.starts_on:
            self.starts_on = now_datetime()

        # if start == end this scenario doesn't make sense i.e. it starts and ends at the same second!
        self.ends_on = None if self.starts_on == self.ends_on else self.ends_on

        if self.starts_on and self.ends_on:
            self.validate_from_to_dates("starts_on", "ends_on")

        if self.repeat_on == "Daily" and self.ends_on and getdate(self.starts_on) != getdate(self.ends_on):
            frappe.throw(_("Daily Events should finish on the Same Day."))

        if self.sync_with_google_calendar and not self.google_calendar:
            frappe.throw(_("Select Google Calendar to which event should be synced."))

        if not self.sync_with_google_calendar:
            self.add_video_conferencing = 0

    def before_save(self):
        self.set_participants_email()

    def on_update(self):
        self.sync_communication()

    def on_trash(self):
        communications = frappe.get_all(
            "Communication",
            filters={"reference_doctype": self.doctype, "reference_name": self.name},
            pluck="name",
        )
        for communication in communications:
            frappe.delete_doc("Communication", communication, force=True)

    def sync_communication(self):
        if not self.event_participants:
            return

        for participant in self.event_participants:
            if communications := frappe.get_all(
                "Communication",
                filters=[
                    ["Communication", "reference_doctype", "=", self.doctype],
                    ["Communication", "reference_name", "=", self.name],
                    ["Communication Link", "link_doctype", "=", participant.reference_doctype],
                    ["Communication Link", "link_name", "=", participant.reference_docname],
                ],
                pluck="name",
                distinct=True,
            ):
                for comm in communications:
                    communication = frappe.get_doc("Communication", comm)
                    self.update_communication(participant, communication)
            else:
                meta = frappe.get_meta(participant.reference_doctype)
                if hasattr(meta, "allow_events_in_timeline") and meta.allow_events_in_timeline == 1:
                    self.create_communication(participant)

    def create_communication(self, participant: "EventParticipants"):
        communication = frappe.new_doc("Communication")
        self.update_communication(participant, communication)
        self.communication = communication.name

    def update_communication(self, participant: "EventParticipants", communication: "Communication"):
        communication.communication_medium = "Event"
        communication.subject = self.subject
        communication.content = self.description if self.description else self.subject
        communication.communication_date = self.starts_on
        communication.sender = self.owner
        communication.sender_full_name = get_fullname(self.owner)
        communication.reference_doctype = self.doctype
        communication.reference_name = self.name
        communication.communication_medium = (
            communication_mapping.get(self.event_category) if self.event_category else ""
        )
        communication.status = "Linked"
        communication.add_link(participant.reference_doctype, participant.reference_docname)
        communication.save(ignore_permissions=True)

    def add_participant(self, doctype, docname):
        self.append(
            "event_participants",
            {
                "reference_doctype": doctype,
                "reference_docname": docname,
            },
        )

    def add_participants(self, participants):
        for participant in participants:
            self.add_participant(participant["doctype"], participant["docname"])

    def set_participants_email(self):
        for participant in self.event_participants:
            if participant.email:
                continue

            if participant.reference_doctype != "Contact":
                participant_contact = get_default_contact(
                    participant.reference_doctype, participant.reference_docname
                )
            else:
                participant_contact = participant.reference_docname

            participant.email = (
                frappe.get_value("Contact", participant_contact, "email_id") if participant_contact else None
            )


@frappe.whitelist()
def delete_communication(event, reference_doctype, reference_docname):
    if isinstance(event, str):
        event = json.loads(event)

    deleted_participant = frappe.get_doc(reference_doctype, reference_docname)

    comms = frappe.get_list(
        "Communication",
        filters=[
            ["Communication", "reference_doctype", "=", event.get("doctype")],
            ["Communication", "reference_name", "=", event.get("name")],
            ["Communication Link", "link_doctype", "=", deleted_participant.reference_doctype],
            ["Communication Link", "link_name", "=", deleted_participant.reference_docname],
        ],
        pluck="name",
    )

    for comm in comms:
        frappe.delete_doc("Communication", comm)


def get_permission_query_conditions(user):
    if not user:
        user = frappe.session.user
    return f"""(`tabCalendar Event`.`event_type`='Public' or `tabCalendar Event`.`owner`={frappe.db.escape(user)})"""


def has_permission(doc, user):
    if doc.event_type == "Public" or doc.owner == user:
        return True

    return False


@frappe.whitelist()
def get_events(
    start: date, end: date, user: str | None = None, for_reminder: bool = False, filters=None
) -> list[frappe._dict]:
    user = user or frappe.session.user
    EventLikeDict: TypeAlias = CalendarEvent | frappe._dict
    resolved_events: list[EventLikeDict] = []

    if isinstance(filters, str):
        filters = json.loads(filters)

    filter_condition = get_filters_cond("Calendar Event", filters, [])

    tables = ["`tabCalendar Event`"]
    if "`tabEvent Participants`" in filter_condition:
        tables.append("`tabEvent Participants`")

    event_candidates: list[EventLikeDict] = frappe.db.sql(
        """
        SELECT `tabCalendar Event`.name,
                `tabCalendar Event`.subject,
                `tabCalendar Event`.description,
                `tabCalendar Event`.color,
                `tabCalendar Event`.starts_on,
                `tabCalendar Event`.ends_on,
                `tabCalendar Event`.owner,
                `tabCalendar Event`.all_day,
                `tabCalendar Event`.event_type,
                `tabCalendar Event`.repeat_this_event,
                `tabCalendar Event`.repeat_on,
                `tabCalendar Event`.repeat_till,
                `tabCalendar Event`.monday,
                `tabCalendar Event`.tuesday,
                `tabCalendar Event`.wednesday,
                `tabCalendar Event`.thursday,
                `tabCalendar Event`.friday,
                `tabCalendar Event`.saturday,
                `tabCalendar Event`.sunday
        FROM {tables}
        WHERE (
                (
                    (date(`tabCalendar Event`.starts_on) BETWEEN date(%(start)s) AND date(%(end)s))
                    OR (date(`tabCalendar Event`.ends_on) BETWEEN date(%(start)s) AND date(%(end)s))
                    OR (
                        date(`tabCalendar Event`.starts_on) <= date(%(start)s)
                        AND date(`tabCalendar Event`.ends_on) >= date(%(end)s)
                    )
                )
                OR (
                    date(`tabCalendar Event`.starts_on) <= date(%(start)s)
                    AND `tabCalendar Event`.repeat_this_event=1
                    AND coalesce(`tabCalendar Event`.repeat_till, '3000-01-01') > date(%(start)s)
                )
            )
        {reminder_condition}
        {filter_condition}
        AND (
                `tabCalendar Event`.event_type='Public'
                OR `tabCalendar Event`.owner=%(user)s
                OR EXISTS(
                    SELECT `tabDocShare`.name
                    FROM `tabDocShare`
                    WHERE `tabDocShare`.share_doctype='Calendar Event'
                        AND `tabDocShare`.share_name=`tabCalendar Event`.name
                        AND `tabDocShare`.user=%(user)s
                )
            )
        AND `tabCalendar Event`.status='Open'
        ORDER BY `tabCalendar Event`.starts_on""".format(
            tables=", ".join(tables),
            filter_condition=filter_condition,
            reminder_condition="AND `tabCalendar Event`.send_reminder = 1" if for_reminder else "",
        ),
        {
            "start": start,
            "end": end,
            "user": user,
        },
        as_dict=True,
    )

    def resolve_event(e: EventLikeDict, target_date: "date", repeat_till: "date"):
        if e.repeat_on == "Weekly" and not e[weekdays[target_date.weekday()]]:
            return

        if not (
            e.starts_on.date() <= target_date
            and target_date >= start
            and target_date <= end
            and target_date <= repeat_till
        ):
            return

        ends_on_date = add_days(target_date, (e.ends_on - e.starts_on).days) if e.ends_on else None

        if ends_on_date and e.repeat_till and ((ends_on_date > e.repeat_till) or (ends_on_date < start)):
            return

        new_event = e.copy()

        new_event.original_starts_on = new_event.starts_on
        new_event.original_ends_on = new_event.ends_on

        new_event.starts_on = datetime.combine(target_date, e.starts_on.time())
        new_event.ends_on = datetime.combine(ends_on_date, e.ends_on.time()) if ends_on_date else None

        resolved_events.append(new_event)

    for e in event_candidates:
        if not e.repeat_this_event:
            resolved_events.append(e)
            continue

        if e.repeat_till and e.repeat_till < start:
            continue

        repeat_till = getdate(e.repeat_till or "3000-01-01")

        if e.repeat_on == "Daily":
            target_date = start
            while target_date <= end:
                resolve_event(e, target_date=target_date, repeat_till=repeat_till)
                target_date = add_days(target_date, 1)

        elif e.repeat_on == "Weekly":
            target_date = start
            while target_date <= end:
                resolve_event(e, target_date=target_date, repeat_till=repeat_till)
                target_date = add_days(target_date, 1)

        elif e.repeat_on == "Monthly":
            first_occurence_in_range = e.starts_on.date()
            jump_ahead = month_diff(start, first_occurence_in_range) - 1
            target_date = add_months(first_occurence_in_range, jump_ahead)

            while target_date <= end:
                resolve_event(e, target_date=target_date, repeat_till=repeat_till)
                target_date = add_months(target_date, 1)

        elif e.repeat_on == "Yearly":
            first_occurence_in_range = e.starts_on.date()
            jump_ahead = month_diff(start, first_occurence_in_range) // 12
            target_date = add_years(first_occurence_in_range, jump_ahead)

            while target_date <= end:
                resolve_event(e, target_date=target_date, repeat_till=repeat_till)
                target_date = add_years(target_date, 1)

    for event in resolved_events:
        for fieldname in weekdays:
            event.pop(fieldname, None)

    return resolved_events


def delete_events(ref_type, ref_name, delete_event=False):
    participations = frappe.get_all(
        "Event Participants",
        filters={"reference_doctype": ref_type, "reference_docname": ref_name, "parenttype": "Calendar Event"},
        fields=["parent", "name"],
    )

    if participations:
        for participation in participations:
            if delete_event:
                frappe.delete_doc("Calendar Event", participation.parent, for_reload=True)
            else:
                total_participants = frappe.get_all(
                    "Event Participants", filters={"parenttype": "Calendar Event", "parent": participation.parent}
                )

                if len(total_participants) <= 1:
                    frappe.db.delete("Calendar Event", {"name": participation.parent})
                    frappe.db.delete("Event Participants", {"name": participation.name})


# Close events if ends_on or repeat_till is less than now_datetime

def set_status_of_events():
    events = frappe.get_list("Calendar Event", filters={"status": "Open"}, fields=["name", "ends_on", "repeat_till"])
    for event in events:
        if (event.ends_on and getdate(event.ends_on) < getdate(nowdate())) or (
            event.repeat_till and getdate(event.repeat_till) < getdate(nowdate())
        ):
            frappe.db.set_value("Calendar Event", event.name, "status", "Closed") 