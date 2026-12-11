// Copyright (c) 2024, QualitasSocialTech and contributors
// For license information, please see license.txt

frappe.ui.form.on("Volunteer", {
	refresh(frm) {
		if(!frm.is_new()) {
			fetch_related_beneficiaries(frm)
			fetch_supervised_activities(frm)
		}
		
		// First, hide the add all button label
		frm.set_df_property('hobbies_add_all_button', 'label', '');
		
		// Add buttons in the dedicated HTML field, positioned below the hobbies field
		$(frm.fields_dict['hobbies_add_all_button'].wrapper).html(`
			<style>
				.hobbies-buttons-container {
					display: flex;
					flex-wrap: wrap;
					gap: 8px;
					justify-content: flex-start;
					padding: 0 10px 15px 0;
					width: 100%;
					margin-top: -15px;
				}
				.hobbies-buttons-container .btn {
					white-space: normal;
					word-wrap: break-word;
					height: auto;
					min-height: 28px;
					padding: 4px 10px;
					text-align: center;
					flex: 0 1 auto;
				}
				@media (max-width: 767px) {
					.hobbies-buttons-container {
						justify-content: center;
					}
				}
			</style>
			<div class="hobbies-buttons-container">
				<button class="btn btn-sm btn-primary add-all-interests-btn">
					${__('Add all hobbies')}
				</button>
				<button class="btn btn-sm btn-danger remove-all-interests-btn">
					${__('Remove all hobbies')}
				</button>
			</div>
		`);
		
		// Add click event to the buttons
		$(frm.fields_dict['hobbies_add_all_button'].wrapper).find('.add-all-interests-btn').on('click', function() {
			addAllInterests(frm);
			return false;
		});
		
		$(frm.fields_dict['hobbies_add_all_button'].wrapper).find('.remove-all-interests-btn').on('click', function() {
			removeAllInterests(frm);
			return false;
		});
	},
    validate: function (frm) {
        frm.doc.beneficiaries_list = []
		frm.refresh_field("beneficiaries_list")
		
		frm.doc.supervised_activities = []
		frm.refresh_field("supervised_activities")
    },
	onload: function (frm) {
        if (!frm.doc.mobile || frm.doc.mobile === "") {
            frm.doc.mobile = "+34-"
            frm.refresh_field('mobile');
        }
    },
});

// Function to add all available interests/hobbies to the volunteer
let addAllInterests = function(frm) {
    frappe.call({
        method: 'frappe.client.get_list',
        args: {
            doctype: 'Hobby',
            fields: ['name', 'item'],
            limit_page_length: 500
        },
        callback: function(response) {
            if (response.message) {
                // Get current hobbies to avoid duplicates
                let currentHobbies = [];
                if (frm.doc.hobbies) {
                    currentHobbies = frm.doc.hobbies.map(h => h.hobby);
                }
                
                // Add each hobby not already in the list
                response.message.forEach(hobby => {
                    if (!currentHobbies.includes(hobby.name)) {
                        let row = frm.add_child('hobbies');
                        // Pre-warm link title cache to show translated label immediately
                        frappe.utils.add_link_title('Hobby', hobby.name, hobby.item);
                        // Set the Link value to the document name (ID)
                        frappe.model.set_value(row.doctype, row.name, 'hobby', hobby.name);
                    }
                });
                
                frm.refresh_field('hobbies');
                frappe.show_alert({
                    message: __('All hobbies added successfully'),
                    indicator: 'green'
                }, 3);
            }
        }
    });
};

// Function to remove all interests/hobbies from the volunteer
let removeAllInterests = function(frm) {
    if (frm.doc.hobbies && frm.doc.hobbies.length > 0) {
        // Clear the entire child table at once
        frm.clear_table('hobbies');
        
        // Refresh the field to update the UI
        frm.refresh_field('hobbies');
        
        // Force Frappe to recognize that the document has changed
        frm.doc.__unsaved = 1;
        frm.dirty();
        
        frappe.show_alert({
            message: __('All hobbies removed successfully'),
            indicator: 'green'
        }, 3);
    } else {
        frappe.show_alert({
            message: __('No hobbies to remove'),
            indicator: 'orange'
        }, 3);
    }
};

const fetch_related_beneficiaries = (frm) => {
	frappe.call({
		doc: frm.doc,
		method: 'get_related_beneficiaries',
		callback: function (data) {
			if (!data.exc && data.message.beneficiaries) {

				frm.doc.num_benef = data.message.num_benef
				frm.refresh_field("num_benef")
                
                frm.doc.beneficiaries_list = []
				frm.refresh_field("beneficiaries_list")

				frm.doc.beneficiaries_list = data.message.beneficiaries
				frm.refresh_field("beneficiaries_list")

			}
		}
	});
}

const fetch_supervised_activities = (frm) => {
	frappe.call({
		doc: frm.doc,
		method: 'get_supervised_activities',
		callback: function (data) {
			if (!data.exc && data.message.activities) {
				frm.doc.num_activities = data.message.num_activities
				frm.refresh_field("num_activities")
                
                frm.doc.supervised_activities = []
				frm.refresh_field("supervised_activities")

				frm.doc.supervised_activities = data.message.activities
				frm.refresh_field("supervised_activities")
			}
		}
	});
}
