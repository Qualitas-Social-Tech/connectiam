// Copyright (c) 2025, QualitasSocialTech and contributors
// For license information, please see license.txt

frappe.ui.form.on("Dynamizer", {
    onload: function (frm) {
        if (!frm.doc.mobile || frm.doc.mobile === "") {
            frm.doc.mobile = "+34-";
            frm.refresh_field('mobile');
        }
    }
});
