// Copyright (c) 2025, QualitasSocialTech and contributors
// Copyright (c) 2015, Frappe Technologies Pvt. Ltd. and Contributors
// MIT License

frappe.views.calendar["Calendar Event"] = {
	field_map: {
		start: "starts_on",
		end: "ends_on",
		id: "name",
		allDay: "all_day",
		title: "subject",
		status: "event_type",
		color: "color",
	},
	style_map: {
		Public: "success",
		Private: "info",
	},
	get_events_method: "connectiam.connectiam.doctype.calendar_event.calendar_event.get_events",
}; 