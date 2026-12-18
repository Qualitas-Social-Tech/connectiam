// Copyright (c) 2024, QualitasSocialTech and contributors
// For license information, please see license.txt

frappe.ui.form.on("Qualitative Interview", {
    onload(frm) {
        // Only one interview per beneficiary: send the user to the existing one
        if (frm.is_new() && frm.doc.beneficiary) {
            frappe.db.get_list("Qualitative Interview", {
                filters: { beneficiary: frm.doc.beneficiary },
                limit: 1
            }).then(result => {
                if (result && result.length > 0) {
                    frappe.set_route("Form", "Qualitative Interview", result[0].name);
                }
            });
        }
    },
});
