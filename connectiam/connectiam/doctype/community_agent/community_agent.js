// Copyright (c) 2024, QualitasSocialTech and contributors
// For license information, please see license.txt

frappe.ui.form.on("Community Agent", {
    refresh(frm) {
        if(!frm.is_new()){ 
			fetch_participating_beneficiaries(frm)
			fetch_offered_activities(frm)
        }
    },
    validate: function (frm) {
        if (!frm.doc.phone_number || frm.doc.phone_number.length <= 4)
			frm.doc.phone_number = undefined
		
        // Patch for "TypeError: locals[doc.doctype] is undefined"
        frm.doc.participating_beneficiaries = []
		frm.refresh_field("participating_beneficiaries")
        frm.doc.offered_activities = []
		frm.refresh_field("offered_activities")

    },
    onload: function (frm) {
        if (!frm.doc.phone_number || frm.doc.phone_number === "") {
            frm.doc.phone_number = "+34-"
            frm.refresh_field('phone_number');
        }
    }
});

const fetch_participating_beneficiaries = (frm) => {
	
	frappe.call({
		doc: frm.doc,
		method: 'get_participating_beneficiaries',
		callback: function (data) {
			if (!data.exc) {
				if (data.message.beneficiaries) {
                    frm.doc.num_benef = data.message.num_benef
					frm.refresh_field('num_benef')
                    
					frm.doc.participating_beneficiaries = []
					frm.refresh_field("participating_beneficiaries")

					frm.doc.participating_beneficiaries = data.message.beneficiaries
					frm.refresh_field("participating_beneficiaries")

					//configure_activity_tables($(frm.fields_dict['participants_agent'].wrapper))
				}
			}
		}
	});
}

const fetch_offered_activities = (frm) => {
    frappe.call({
        doc: frm.doc,
        method: 'get_offered_activities',
        callback: function (data) {
            if (!data.exc && data.message.activities) {
                frm.doc.num_activities = data.message.num_activities
                frm.refresh_field("num_activities")

                frm.doc.offered_activities = []
                frm.refresh_field("offered_activities")

                frm.doc.offered_activities = data.message.activities
                frm.refresh_field("offered_activities")
            }
        }
    });
}