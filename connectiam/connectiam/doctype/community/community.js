// Copyright (c) 2025, QualitasSocialTech and contributors
// For license information, please see license.txt

frappe.ui.form.on("Community", {
	setup(frm) {
		frm.set_query("user", "referents", function(doc, cdt, cdn) {
			const existing = (doc.referents || [])
				.map(r => r.user)
				.filter(Boolean);
			return {
				query: "connectiam.connectiam.doctype.community.community.allowed_community_users",
				filters: { exclude_users: existing },
			};
		});

		frm.set_query("beneficiary", "beneficiaries", function(doc, cdt, cdn) {
			const existingBeneficiaries = (doc.beneficiaries || [])
				.map(r => r.beneficiary)
				.filter(Boolean);
			if (!existingBeneficiaries.length) {
				return {};
			}
			return {
				filters: [["Beneficiary", "name", "not in", existingBeneficiaries]],
			};
		});
	},
});
