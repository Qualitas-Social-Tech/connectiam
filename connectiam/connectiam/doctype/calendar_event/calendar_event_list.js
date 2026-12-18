// Copyright (c) 2025, QualitasSocialTech and contributors
// Copyright (c) 2015, Frappe Technologies Pvt. Ltd. and Contributors
// MIT License

frappe.listview_settings["Calendar Event"] = {
	add_fields: ["starts_on", "ends_on"],
	onload: function () {
		frappe.route_options = {
			status: "Open",
		};
	},
}; 