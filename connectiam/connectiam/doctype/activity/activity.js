// Copyright (c) 2024, QualitasSocialTech and contributors
// For license information, please see license.txt

let assigned_beneficiaries_count = 0;
// Add this debounce function at the top of your file
const debounce = (func, wait) => {
    let timeout;
    return function executedFunction(...args) {
        const later = () => {
            clearTimeout(timeout);
            func(...args);
        };
        clearTimeout(timeout);
        timeout = setTimeout(later, wait);
    };
};

// At the top of the file, outside any other function or event handler
const setTextFieldDefaultHeight = (wrapper, height) => {
    wrapper.querySelector('.input-with-feedback.form-control').style.height = `${height}px`;
};

// Helpers to hide/show a specific Tab by its Tab Break fieldname without affecting others
const showTabByFieldname = (frm, fieldname) => {
    const $w = $(frm.wrapper);
    $w.find(`.form-tabs .nav-link[data-fieldname="${fieldname}"]`).closest('.nav-item').show();
    $w.find(`.tab-content .tab-pane[data-fieldname="${fieldname}"]`).show();
};

const hideTabByFieldname = (frm, fieldname) => {
    const $w = $(frm.wrapper);
    const $link = $w.find(`.form-tabs .nav-link[data-fieldname="${fieldname}"]`);
    const $item = $link.closest('.nav-item');
    const isActive = $link.hasClass('active');
    // If the tab we're hiding is active, switch to the first visible tab
    if (isActive) {
        const $firstVisible = $w.find('.form-tabs .nav-link:visible').not($link).first();
        if ($firstVisible.length) {
            $firstVisible.trigger('click');
        }
    }
    $item.hide();
    $w.find(`.tab-content .tab-pane[data-fieldname="${fieldname}"]`).hide();
};

// Hide only the Beneficiaries tab for users with Dynamizer role (checked server-side)
const updateBeneficiariesTabVisibilityFromServer = (frm) => {
    // default: ensure tab is visible until the server says otherwise
    showTabByFieldname(frm, 'tb_beneficiaries');
    frappe.call({
        method: 'connectiam.api.role_api.is_current_user_dynamizer',
        callback: function(r) {
            const isDynamizer = !!(r && r.message);
            // Apply after layout render cycle
            setTimeout(() => {
                if (isDynamizer) {
                    hideTabByFieldname(frm, 'tb_beneficiaries');
                } else {
                    showTabByFieldname(frm, 'tb_beneficiaries');
                }
            }, 0);
        },
        error: function() {
            // On error, leave tab visible
            showTabByFieldname(frm, 'tb_beneficiaries');
        }
    });
};

frappe.ui.form.on("Activity", {
    onload: function (frm) {
        if (frm.is_new() && !frm.doc.organized_by_user) {
            frm.set_value('organized_by_user', frappe.session.user);
        }
        updateBeneficiariesTabVisibilityFromServer(frm);
    },
    refresh: function (frm) {
        const { wrapper: descWrapper } = frm.fields_dict['activity_description'];
        const { wrapper: obsWrapper } = frm.fields_dict['activity_notes'];
        setTextFieldDefaultHeight(descWrapper, 95);
        setTextFieldDefaultHeight(obsWrapper, 179);
        fetchCommunityAgentAddress(frm);
        renderFirstImage(frm);
        renderGmaps(frm);
        //renderUrls(frm);

        // Set initial state of accessibility_notes based on accessibility value
        frm.trigger('accessibility');
        
        // Set initial state of community_agent based on community_agents_premises value
        frm.trigger('community_agents_premises');

        if (!frm.is_new()) {
            Promise.all([
                fetchAssignedBeneficiaries(frm),
                fetchSuggestedBeneficiaries(frm)
            ]).catch(error => console.error('Error fetching beneficiaries:', error));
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

        // Ensure repeat rule and render duration on refresh
        ensureRepeatSameDate(frm, false);
        renderActivityDuration(frm);

        // Apply visibility for blueprint-specific fields (Cinema/Walk)
        applyBlueprintSpecificVisibility(frm);

        // Hide only the Beneficiaries tab if current user is a Dynamizer
        updateBeneficiariesTabVisibilityFromServer(frm);
    },

    created_from_blueprint: function(frm) {
        applyBlueprintSpecificVisibility(frm);
    },

    repeat_activity: function(frm) {
        ensureRepeatSameDate(frm, true);
        renderActivityDuration(frm);
    },

    activity_start: function(frm) {
        ensureRepeatSameDate(frm, true);
        renderActivityDuration(frm);
    },

    activity_end: function(frm) {
        ensureRepeatSameDate(frm, true);
        renderActivityDuration(frm);
    },

    accessibility: function(frm) {
        // Toggle visibility and requirement of accessibility_notes based on accessibility value
        if (frm.doc.accessibility) {
            frm.set_df_property('accessibility_notes', 'hidden', 0);
            if(!frm.doc.community_agents_premises) {
                frm.set_df_property('accessibility_notes', 'reqd', 1);
            }
        } else {
            frm.set_df_property('accessibility_notes', 'hidden', 1);
            frm.set_df_property('accessibility_notes', 'reqd', 0);
            // Clear the field when hiding it
            frm.set_value('accessibility_notes', '');
        }
    },
    
    community_agents_premises: function(frm) {
        // Toggle requirement of community_agent field based on community_agents_premises value
        if (frm.doc.community_agents_premises) {
            frm.set_df_property('community_agent', 'reqd', 1);
            
            // If community agent is already selected, fetch their address and municipality
            if (frm.doc.community_agent) {
                fetchCommunityAgentAddress(frm);
            }
        } else {
            frm.set_df_property('community_agent', 'reqd', 0);
            frm.set_df_property('address', 'read_only', 0);
            frm.set_df_property('municipality', 'read_only', 0);
            frm.set_df_property('accessibility', 'read_only', 0);
            frm.set_df_property('accessibility_notes', 'read_only', 0);
            
            // Don't reset the values when unchecking, just make them editable
        }
    },
    
    community_agent: function(frm) {
        // When community agent changes and premises is checked, fetch their address
        if (frm.doc.community_agents_premises && frm.doc.community_agent) {
            fetchCommunityAgentAddress(frm);
        }
    },

    validate: function (frm) {

        // Enforce repeat rule one last time before saving
        ensureRepeatSameDate(frm, true);

        // Convert assigned beneficiaries count and capacity to integers
        const capacity = parseInt(frm.doc.capacity) || 0;

        if (frm.doc.limited_places && capacity < assigned_beneficiaries_count) {
            frappe.throw(__('Cannot save: Capacity cannot be less than current participant count'));
        }

        if (frm.doc.activity_end && moment(frm.doc.activity_end).diff(frm.doc.activity_start, 'seconds', true) < 0)
            frappe.throw("The end date cannot be earlier than the start date");
    },

    capacity: function(frm) {
        const capacity = parseInt(frm.doc.capacity) || 0;
        if (frm.doc.capacity && assigned_beneficiaries_count && 
            assigned_beneficiaries_count > capacity ) {
            frm.set_df_property('capacity', 'invalid', true);
            frm.set_df_property('capacity', 'description', 'Capacity cannot be less than current participant count');
        }else if(capacity <=0 ) {
            frm.set_df_property('capacity', 'invalid', true);
            frm.set_df_property('capacity', 'description', 'Capacity needs to be greater than zero.');
        }
        else {
            frm.set_df_property('capacity', 'invalid', false);
            frm.set_df_property('capacity', 'description', '');
        }
        
        // Update free slots when capacity changes
        if (frm.doc.limited_places && frm.doc.capacity) {
            frm.doc.free_slots = Math.max(0, capacity - assigned_beneficiaries_count);
            frm.refresh_field("free_slots");
        }
    },
    
    limited_places: function(frm) {
        // Update free slots when limited_places is toggled
        if (frm.doc.limited_places && frm.doc.capacity) {
            const capacity = parseInt(frm.doc.capacity) || 0;
            frm.doc.free_slots = Math.max(0, capacity - assigned_beneficiaries_count);
            frm.refresh_field("free_slots");
        }
    }
});

// Function to add all available interests/hobbies to the activity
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
                        // Set the Link to the document name (ID)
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

// Function to remove all interests/hobbies from the activity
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

let renderGmaps = function (frm) {
       // Check if any address fields are present
    if (!frm.doc.address) {
        $(frm.fields_dict['map_preview'].wrapper).html('');
        return;
    }

    let municipality_INE = frm.doc.municipality

    let query = `${frm.doc.address ?? ""}}`
    let gmapsKey = '';
    // Get Google Maps API key via whitelisted endpoint to avoid permission checks
    frappe.call({
        method: 'connectiam.api.settings_api.get_gmaps_api_key',
        callback: function(r) {
            const key = r && r.message;
            if (key) {
                gmapsKey = key;

				$(frm.fields_dict['map_preview'].wrapper).html(`
					<div>
					<iframe
					width="500"
					height="300"
					frameborder="0" style="border:0; display: block; margin: auto;"
					referrerpolicy="no-referrer-when-downgrade"
					src="https://www.google.com/maps/embed/v1/place?key=${gmapsKey}&q=${query}"&hl=es&z=14&amp;output=embed
					allowfullscreen>
					</iframe>
					</div>`);
            }
        },
        error: function(err) {
            console.error("Error fetching Google Maps API key:", err);
        }
    });
}
// Renders the first image from the image_urls field
const renderFirstImage = (frm) => {
    const { image, activity_title } = frm.doc;
    const wrapper = frm.fields_dict['activity_image'].wrapper;

    if (image) {
        wrapper.innerHTML = `<img src="${image}" alt="${activity_title || 'Activity image'}" style="width:350px; border-radius:8px;">`;
    } else {
        wrapper.innerHTML = "";
    }
};


// Renders URL fields as clickable links
const renderUrls = (frm) => {
    ['activity_url', 'general_url'].forEach(fieldName => {
        const url = frm.doc[fieldName];
        const wrapper = frm.fields_dict[`${fieldName}_preview`].wrapper;

        if (url) {
            const fieldLabel = frm.fields_dict[fieldName].df.label;
            wrapper.innerHTML = `
                <div class="form-group">
                    <div class="clearfix">
                        <label class="control-label" style="padding-right: 0px;">${fieldLabel}: </label>
                    </div>
                    <a href="${url}">${url}</a>
                </div>`;
        } else {
            wrapper.innerHTML = "";
        }
    });
};

// Fetches and renders the list of assigned beneficiaries
const fetchAssignedBeneficiaries = (frm) => {
    return new Promise((resolve, reject) => {
        frappe.call({
            doc: frm.doc,
            method: 'get_assigned_beneficiaries',
            callback: function (data) {
                if (!data.exc) {
                    frm.doc.assigned_beneficiaries_count = data.message.assigned_beneficiaries_list.length;

					// Count participants: Accepted, Joined, Prescribed
					frm.doc.assigned_beneficiaries_count = data.message.assigned_beneficiaries_list.filter(
						ba => ["Accepted", "Joined", "Prescribed"].includes(ba.status)
					).length;
                    frm.refresh_field("assigned_beneficiaries_count");
                    
                    assigned_beneficiaries_count = parseInt(frm.doc.assigned_beneficiaries_count);
                    
                    // Calculate free slots if limited places is enabled
                    if (frm.doc.limited_places && frm.doc.capacity) {
                        frm.doc.free_slots = Math.max(0, parseInt(frm.doc.capacity) - assigned_beneficiaries_count);
                        frm.refresh_field("free_slots");
                    }
                    // TODO
                    renderBeneficiariesTable(frm, data.message.assigned_beneficiaries_list, "assigned_beneficiaries_list", "Assigned Beneficiaries", "assigned");
                   //renderAssignedBeneficiariesTable(frm, data.message.assigned_beneficiaries_list);
                    resolve(data);
                } else {
                    reject(data.exc);
                }
            }
        });
    });
};

// Fetches and renders the list of suggested beneficiaries
const fetchSuggestedBeneficiaries = (frm) => {
    return new Promise((resolve, reject) => {
        frappe.call({
            doc: frm.doc,
            method: 'get_suggested_beneficiaries',
            callback: function (data) {
                if (!data.exc) {
                    renderBeneficiariesTable(frm, data.message.suggested_beneficiaries_list,"suggested_beneficiaries_list", "Beneficiaries with matching interests", "suggested");
                    resolve(data);
                } else {
                    reject(data.exc);
                }
            }
        });
    });
};

// Recommends an activity to a beneficiary and updates the tables
const recommendActivityToBeneficiary = debounce((activityId, beneficiaryId, frm, doneCb) => {
    const payload = JSON.stringify({ activity: activityId, beneficiary: beneficiaryId });
    frappe.call({
        method: "connectiam.connectiam.doctype.beneficiary_activity.beneficiary_activity.recommend_activity_to_beneficiary",
        args: { data: payload },
        callback: function (r) {
            if (r.message && r.message.error) {
                frappe.msgprint(r.message.error);
                console.error(r.message.error);
            } else {
                Promise.all([
                    fetchAssignedBeneficiaries(frm),
                    fetchSuggestedBeneficiaries(frm)
                ]).catch(error => console.error('Error updating beneficiaries:', error));
            }
            if (typeof doneCb === 'function') doneCb();
        }
    });
}, 300); // 300ms debounce time

// Prescribes an activity to a beneficiary and updates the tables
const prescribeActivityToBeneficiary = debounce((activityId, beneficiaryId, frm, doneCb) => {
    const payload = JSON.stringify({ activity: activityId, beneficiary: beneficiaryId });
    frappe.call({
        method: "connectiam.connectiam.doctype.beneficiary_activity.beneficiary_activity.prescribe_activity_to_beneficiary",
        args: { data: payload },
        callback: function (r) {
            if (r.message && r.message.error) {
                frappe.msgprint(r.message.error);
                console.error(r.message.error);
            } else {
                Promise.all([
                    fetchAssignedBeneficiaries(frm),
                    fetchSuggestedBeneficiaries(frm)
                ]).catch(error => console.error('Error updating beneficiaries:', error));
            }
            if (typeof doneCb === 'function') doneCb();
        }
    });
}, 300);

// Add this new function to handle unregistry
const unregisterBeneficiaryFromActivity = debounce((activityId, beneficiaryId, frm) => {
    frappe.confirm(
        __('Are you sure you want to unregister the beneficiary from this activity?'),
        () => {
            const payload = JSON.stringify({ activity: activityId, beneficiary: beneficiaryId });
            frappe.call({
                method: "connectiam.connectiam.doctype.beneficiary_activity.beneficiary_activity.unregister_beneficiary_from_activity",
                args: { data: payload },
                callback: function (r) {
                    if (r.message && r.message.error) {
                        frappe.msgprint(r.message.error);
                        console.error(r.message.error);
                    } else {
                        Promise.all([
                            fetchAssignedBeneficiaries(frm),
                            fetchSuggestedBeneficiaries(frm)
                        ]).catch(error => console.error('Error updating beneficiaries:', error));
                    }
                }
            });
        }
    );
}, 300);

// Generic function to render a table of beneficiaries
const renderBeneficiariesTable = (frm, beneficiaries, containerId, headerText, tableType) => {
	const container = frm.fields_dict[containerId].wrapper;
	
	// Empty-state: show a message instead of an empty table
	if (!beneficiaries || beneficiaries.length === 0) {
		container.innerHTML = `<label class="control-label" style="font-size: 130%;">${__(headerText)}</label>` +
			`<div class=\"text-muted\" style=\"padding: 8px 0;\">${__(tableType === 'assigned' ? 'No beneficiaries are currently assigned.' : 'No beneficiaries with matching interests found right now.')}</div>`;
		return;
	}
	
	const table = document.createElement('table');
	table.className = 'form-group grid-field form-grid beneficiaries-table';
	table.style.width = '100%';

	const headerRow = `
		<tr class="grid-heading-row">
			<th class="col grid-static-col col-xs-4">${__('Name')}</th>
			${tableType === 'assigned' ? '<th class="col grid-static-col col-xs-2">' + __('Status') + '</th>' : ''}
			${tableType === 'assigned' ? '<th class="col grid-static-col col-xs-2">' + __('Attendance') + '</th>' : ''}
		${tableType === 'suggested' ? '<th class="col grid-static-col col-xs-4">' + __('Matching interests') + '</th>' : ''}
		<th class="col grid-static-col col-xs-1">${__('Action')}</th>
		</tr>
	`;

	const rows = beneficiaries.map(b => `
		<tr class="grid-row">
			<td class="col grid-static-col col-xs-4"><a class="text-primary" style="text-decoration: underline; cursor: pointer;" href="/app/beneficiary/${b.beneficiary}">${b.nickname}</a></td>
			${tableType === 'assigned' ? '<td class="col grid-static-col col-xs-2">' + __(b.status || '') + '</td>' : ''}
			${tableType === 'assigned' ? '<td class="col grid-static-col col-xs-2">' + (b.attendance_status === 'Absent' ? (__('Absent') + '<div class="text-muted" style="font-size: 11px;">' + __(b.absence_reason || 'Unknown reason') + '</div>') : __(b.attendance_status || 'Unknown')) + '</td>' : ''}
			${tableType === 'suggested' ? '<td class="col grid-static-col col-xs-4">' + b.hobbies + '</td>' : ''}
			<td class="col grid-static-col col-xs-1" style="text-align: center; vertical-align: middle;">
				${tableType === 'assigned' 
					? `<button class=\"btn btn-xs btn-danger action-unregister\" data-activity=\"${frm.doc.name}\" data-beneficiary=\"${b.beneficiary}\">➖ ${__("Unregister")}</button>`
					: `
						<button class=\"btn btn-xs btn-success action-recommend\" style=\"display:block;margin:0 auto;width:100%;\" data-activity=\"${frm.doc.name}\" data-beneficiary=\"${b.beneficiary}\">➕ ${__("Recommend")}</button>
						<div style=\"height:6px;\"></div>
						<button class=\"btn btn-xs btn-warning action-prescribe\" style=\"display:block;margin:0 auto;width:100%;\" data-activity=\"${frm.doc.name}\" data-beneficiary=\"${b.beneficiary}\">🩺 ${__("Prescribe")}</button>
					`}
			</td>
		</tr>
	`).join('');

	table.innerHTML = `
		<thead class="grid-heading-row">${headerRow}</thead>
		<tbody class="grid-body">${rows}</tbody>
	`;

	container.innerHTML = `<label class="control-label" style="font-size: 130%;">${__(headerText)}</label>`;
	container.appendChild(table);

	// Enable vertical borders and set vertical alignment for all cells
	container.querySelectorAll('td, th').forEach(cell => cell.style.border = '1px solid var(--table-border-color)');

	// Update the event listener to handle recommend, prescribe, and unregister actions
	container.addEventListener('click', function (e) {
		const button = e.target.closest('.btn-xs');
		if (button) {
			e.preventDefault();
			e.stopPropagation();
			const activityName = button.dataset.activity;
			const beneficiaryName = button.dataset.beneficiary;
			
			if (tableType === 'assigned') {
				unregisterBeneficiaryFromActivity(activityName, beneficiaryName, frm);
			} else {
				// prevent rapid double-clicks per beneficiary-action
				frm._inFlightBA = frm._inFlightBA || new Set();
				let key;
				if (button.classList.contains('action-prescribe')) {
					key = `${activityName}::${beneficiaryName}::prescribe`;
					if (frm._inFlightBA.has(key)) return;
					frm._inFlightBA.add(key);
					button.disabled = true;
					prescribeActivityToBeneficiary(activityName, beneficiaryName, frm, () => {
						frm._inFlightBA.delete(key);
						button.disabled = false;
					});
				} else {
					key = `${activityName}::${beneficiaryName}::recommend`;
					if (frm._inFlightBA.has(key)) return;
					frm._inFlightBA.add(key);
					button.disabled = true;
					recommendActivityToBeneficiary(activityName, beneficiaryName, frm, () => {
						frm._inFlightBA.delete(key);
						button.disabled = false;
					});
				}
			}
		}
	});
};

// Function to fetch community agent's address and set it in the address field
const fetchCommunityAgentAddress = (frm) => {
    if (!frm.doc.community_agent) return;
    if (!frm.doc.community_agents_premises) return;

    frappe.db.get_doc('Community Agent', frm.doc.community_agent)
        .then(doc => {
            // Set address if available
            if (doc && doc.phys_address) {
                frm.set_value('address', doc.phys_address);
                frm.set_df_property('address', 'read_only', 1);
            } else {
                // If community agent has no address, let user know
                frm.set_value('address', '');
                frm.set_df_property('address', 'read_only', 0);
                frappe.show_alert({
                    message: __('Selected Community Agent does not have an address set.'),
                    indicator: 'orange'
                }, 5);
            }
            
            // Set municipality if available
            if (doc && doc.municipality) {
                frm.set_value('municipality', doc.municipality);
                frm.set_df_property('municipality', 'read_only', 1);
            } else {
                frappe.show_alert({
                    message: __('Selected Community Agent does not have a municipality set.'),
                    indicator: 'orange'
                }, 5);
            }
            
            // Set accessibility if available
            if (doc && doc.accessibility) {
                frm.set_value('accessibility', doc.accessibility);
                frm.set_df_property('accessibility', 'read_only', 1);
                
                // Set accessibility_notes if accessibility is true and notes are available
                if (doc.accessibility && doc.accessibility_notes) {
                    frm.set_value('accessibility_notes', doc.accessibility_notes);
                    frm.set_df_property('accessibility_notes', 'read_only', 1);
                } else if (doc.accessibility) {
                    // If accessibility is true but no notes available
                    frm.set_value('accessibility_notes', '');
                    frm.set_df_property('accessibility_notes', 'read_only', 0);
                }
            } else {
                // If community agent has no accessibility setting, let user set it
                frm.set_df_property('accessibility', 'read_only', 0);
                frm.set_df_property('accessibility_notes', 'read_only', 0);
            }
        })
        .catch(err => {
            console.error('Error fetching Community Agent data:', err);
            frm.set_df_property('address', 'read_only', 0);
            frm.set_df_property('municipality', 'read_only', 0);
            frm.set_df_property('accessibility', 'read_only', 0);
            frm.set_df_property('accessibility_notes', 'read_only', 0);
        });
};

// Ensure same date (not time) when activity repeats; optionally warn the user
const ensureRepeatSameDate = (frm, warnIfAdjusted) => {
	const { repeat_activity, activity_start, activity_end } = frm.doc || {};
	if (!repeat_activity || !activity_start || !activity_end) return;

	const start = moment(activity_start);
	const end = moment(activity_end);
	if (!start.isValid() || !end.isValid()) return;

	const startDate = start.format('YYYY-MM-DD');
	const endDate = end.format('YYYY-MM-DD');
	if (startDate !== endDate) {
		const adjusted = start.clone().hour(end.hour()).minute(end.minute()).second(end.second());
		frm.set_value('activity_end', adjusted.format('YYYY-MM-DD HH:mm:ss'));
		if (warnIfAdjusted) {
			frappe.show_alert({
				message: __('End date adjusted to match start date for repeating activity.'),
				indicator: 'orange'
			}, 5);
		}
	}
};

// Renders the duration based on start and end datetimes
const renderActivityDuration = (frm) => {
	const container = frm.fields_dict['activity_duration'] && frm.fields_dict['activity_duration'].wrapper;
	if (!container) return;

	const { activity_start, activity_end } = frm.doc;
	if (!activity_start || !activity_end) {
		container.innerHTML = '';
		return;
	}

	const start = moment(activity_start);
	const end = moment(activity_end);
	if (!start.isValid() || !end.isValid() || !end.isAfter(start)) {
		container.innerHTML = '';
		return;
	}

	const totalMinutes = end.diff(start, 'minutes');
	const days = Math.floor(totalMinutes / (24 * 60));
	const hours = Math.floor((totalMinutes % (24 * 60)) / 60);
	const minutes = totalMinutes % 60;

	const parts = [];
	if (days) parts.push(`${days} ${days === 1 ? __('day') : __('days')}`);
	if (hours) parts.push(`${hours} ${hours === 1 ? __('hour') : __('hours')}`);
	if (minutes || parts.length === 0) parts.push(`${minutes} ${minutes === 1 ? __('minute') : __('minutes')}`);

	container.innerHTML = `
		<div class="form-group" style="margin-top: -10px;">
			<div style="font-weight: 600;">${__('Duration')}</div>
			<div>${parts.join(' · ')}</div>
		</div>
	`;
};

// Toggle visibility for fields depending on blueprint type
const applyBlueprintSpecificVisibility = (frm) => {
	const hideAll = () => {
		frm.set_df_property('movie_or_play', 'hidden', 1);
		frm.set_df_property('starting_point', 'hidden', 1);
		frm.set_df_property('destination_point', 'hidden', 1);
	};

	if (!frm.doc.created_from_blueprint) {
		hideAll();
		return;
	}

	frappe.db.get_value('Activity Blueprint', frm.doc.created_from_blueprint, 'blueprint_type')
		.then(r => {
			const type = r && r.message && r.message.blueprint_type;
			if (type === 'Cinema') {
				frm.set_df_property('movie_or_play', 'hidden', 0);
				frm.set_df_property('starting_point', 'hidden', 1);
				frm.set_df_property('destination_point', 'hidden', 1);
			} else if (type === 'Walk') {
				frm.set_df_property('movie_or_play', 'hidden', 1);
				frm.set_df_property('starting_point', 'hidden', 0);
				frm.set_df_property('destination_point', 'hidden', 0);
			} else {
				hideAll();
			}
		})
		.catch(() => hideAll());
};