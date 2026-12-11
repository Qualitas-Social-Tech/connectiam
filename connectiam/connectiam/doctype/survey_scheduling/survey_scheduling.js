// Copyright (c) 2025, QualitasSocialTech and contributors
// For license information, please see license.txt

frappe.ui.form.on("Survey Scheduling", {
    setup(frm) {
        frm.set_query("target_role", () => ({ filters: {} }));
        frm.set_query("target_community", () => ({ filters: { workspace: frm.doc.workspace || undefined } }));
        frm.set_query("target_beneficiary", () => ({ filters: { workspace: frm.doc.workspace || undefined } }));
    },
    refresh(frm) {
        toggle_fields(frm);
    },
    target_type(frm) {
        toggle_fields(frm);
    },
});

function toggle_fields(frm) {
    const t = frm.doc.target_type;
    frm.toggle_display("target_role", t === "Role");
    frm.toggle_display("target_community", t === "Community");
    frm.toggle_display("target_beneficiary", t === "Beneficiary");
}
