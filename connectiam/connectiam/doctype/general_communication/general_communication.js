// Copyright (c) 2025, QualitasSocialTech and contributors
// For license information, please see license.txt

frappe.ui.form.on("General Communication", {
    setup(frm) {
        // Set dynamic queries limited to workspace
        frm.set_query("target_role", () => {
            return {
                filters: {},
                // server-side permission_query_conditions already limit Role per workspace
            };
        });
        frm.set_query("target_community", () => {
            return {
                filters: {
                    workspace: frm.doc.workspace || undefined,
                },
            };
        });
        frm.set_query("target_beneficiary", () => {
            return {
                filters: {
                    workspace: frm.doc.workspace || undefined,
                },
            };
        });
    },
    refresh(frm) {
        toggle_fields(frm);
        add_descriptions(frm);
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

function add_descriptions(frm) {
    // Translate descriptions come from server via field definitions
}
