// Copyright (c) 2024, QualitasSocialTech and contributors
// For license information, please see license.txt

/*
for fullcalendar import to work, you must add these lines to hooks.py in your frappe app folder. 
Make sure the paths are correct
# include fullcalendar to be used in beneficiary.js
app_include_js = [
	'assets/frappe/js/lib/fullcalendar/fullcalendar.min.js',
]
app_include_css = [
	'assets/frappe/js/lib/fullcalendar/fullcalendar.min.css'
]
*/

frappe.ui.form.on('Beneficiary', {
	refresh: function (frm) {
		// this must be here to avoid cache issues with html/jquery modified stuff
		initform(frm)
		
		// Add custom buttons for Actions menu
		if (!frm.is_new()) {
			frm.add_custom_button(__('Assign Survey'), function() {
				const dialog = new frappe.ui.Dialog({
					title: __('Assign survey'),
					fields: [
						{
							fieldtype: 'Link',
							fieldname: 'survey',
							options: 'Survey',
							label: __('Survey'),
							reqd: 1,
							get_query: () => {
								const filters = {};
								if (frm.doc.workspace) {
									filters['workspace'] = frm.doc.workspace;
								}
								return { filters };
							}
						}
					],
					primary_action_label: __('Assign'),
					primary_action: () => {
						const values = dialog.get_values();
						if (!values || !values.survey) return;
						frappe.call({
							method: 'connectiam.connectiam.doctype.beneficiary.beneficiary.assign_survey_to_beneficiary',
							args: {
								beneficiary: frm.doc.name,
								survey: values.survey
							},
							freeze: true,
							freeze_message: __('Assigning survey...'),
							callback: function(r) {
								if (r && r.message && r.message.ok) {
									frappe.show_alert({ message: __('Survey assigned'), indicator: 'green' }, 3);
									dialog.hide();
								} else if (r && r.message && r.message.error) {
									frappe.msgprint(r.message.error);
								}
							}
						});
					}
				});
				dialog.show();
			}, __('Actions'));

			frm.add_custom_button(__('Prescribe Activity'), function() {
				openPrescribeDialog(frm);
			}, __('Actions'));

			frm.add_custom_button(__('Recommend Activity'), function() {
				openRecommendDialog(frm);
			}, __('Actions'));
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

		
		// Add Support Plan button
		$(frm.fields_dict['support_plan_btn'].wrapper).html(`
			<div style="margin-bottom: 15px;">
				<button class="btn btn-primary get-support-plan-btn">
					${__('Obtenir pla de suport')}
				</button>
			</div>
		`);
		
		// Add click event to the support plan button
		$(frm.fields_dict['support_plan_btn'].wrapper).find('.get-support-plan-btn').on('click', function() {
			frm.call({
				method: 'generate_support_plan',
				doc: frm.doc,
				freeze: true,
				freeze_message: __('Generant pla de suport...'),
				callback: function(r) {
					if (r.message) {
						frm.set_value('support_plan_text', r.message);
						frappe.show_alert({
							message: __('Pla de suport generat correctament'),
							indicator: 'green'
						}, 3);
					}
				}
			});
			return false;
		});
	},


	before_load: function (frm) {
	},
	onload: function (frm) {
        if (!frm.doc.mobile || frm.doc.mobile === "") {
            frm.doc.mobile = "+34-"
            frm.refresh_field('mobile');
        }
		if (!frm.doc.phone || frm.doc.phone === "") {
            frm.doc.phone = "+34-"
            frm.refresh_field('phone');
        }
    },
	validate: function (frm) {
		if (!frm.doc.mobile || frm.doc.mobile.length <= 4)
			frm.doc.mobile = undefined
		
		if (!frm.doc.phone || frm.doc.phone.length <= 4)
			frm.doc.phone = undefined

		if (frm.doc.id_document_number) {
			let person_id = frm.doc.id_document_number.toUpperCase();
			let person_id_type = frm.doc.id_document_type

			if (person_id_type === "DNI") {

				const incorrect_dni = _("The DNI is incorrect. Please enter 8 digits and a letter.")
				if (person_id.length != 9) {
					frappe.throw(incorrect_dni);
					return;
				}

				let dniNumber = person_id.substring(0, 8)
				let dniLetter = person_id.substring(8)

				if (!isNaN(dniLetter)) {
					frappe.throw(incorrect_dni);
					return;
				}

				if (isNaN(dniNumber)) {
					frappe.throw(incorrect_dni);
				}

			}
			else if (person_id_type === "NIE") {
				if (!checkNIECode(person_id)) {
					frappe.throw(_("NIE format is incorrect"));
				}
			}
			else if (person_id_type === "Passport") {
				/*
				Spanish passport numbers are composed of 9 characters, which can be either letters or numbers. The format of a Spanish passport number is as follows:
				- The first two characters are letters, which represent the series of the passport.
				- The next six characters are numbers, which represent the passport number.
				- The final character is a letter, which represents the check digit.
				*/
				if (!checkPassportCode(person_id)) {
					frappe.throw(_("The passport number is incorrect"));
				}
			}
			else {
				frappe.throw(_("Unknown identity document type"));
			}
		}
	},
});
// Function to add all available interests/hobbies to the beneficiary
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
                        // Pre-warm link title cache so grid shows translated label immediately
                        frappe.utils.add_link_title('Hobby', hobby.name, hobby.item);
                        // Set the Link value to the document name (ID)
                        frappe.model.set_value(row.doctype, row.name, 'hobby', hobby.name);
                    }
                });
                
                frm.refresh_field('hobbies');
                //frappe.show_alert({
                   // message: __('All hobbies added successfully'),
                   // indicator: 'green'
               // }, 3);

            }
        }
    });
};

// Function to remove all interests/hobbies from the beneficiary
let removeAllInterests = function(frm) {
    if (frm.doc.hobbies && frm.doc.hobbies.length > 0) {
        // Clear the entire child table at once
        frm.clear_table('hobbies');
        
        // Refresh the field to update the UI
        frm.refresh_field('hobbies');
        
        // Force Frappe to recognize that the document has changed
        frm.doc.__unsaved = 1;
        frm.dirty();
    
    } else {
        frappe.show_alert({
            message: __('No hobbies to remove'),
            indicator: 'orange'
        }, 3);
    }
};

let initform = (frm) => {
	// Hide sidebar blocks
	//$('html').find('.sidebar-image-section').remove();
	$('html').find('.form-attachments').remove();
	$('html').find('.form-assignments').remove();
	$('html').find('.sidebar-rating').remove();
	$('html').find('.form-shared').remove();
	$('html').find('.followed-by-section').remove();
	$('html').find('.form-tags').remove();
	$('html').find('.form-sidebar-stats').remove();
	$('html').find('.menu-btn-group').remove();


	if (frm.doc.dob) {
		renderAge(frm)
	} else {
		$(frm.fields_dict['age_html'].wrapper).html('');
	}


	if (frm.is_new()) {
		cur_frm.toggle_display('dashboard_tab', false);
		frm.scroll_to_field('dashboard_tab');

		//$(frm.fields_dict['activitats_participa'].wrapper).remove()

		// Hide the tables for new Beneficiary
		frm.toggle_display('html_assigned_activities', false);
		frm.toggle_display('html_recommended_activities', false);
		
		// Hide the messaging section for new Beneficiary
		frm.toggle_display('missatgeria_section', false);
		frm.toggle_display('sb_map', false);
		
		
		/* you can trigger click event on particular tab. E.g.
			id = <doctype-name>-<tab-name>-tab */
		$("#beneficiari-tb_general-tab").trigger("click");
	} else {

		// TODO reenable these
		renderGmaps(frm);
		renderCalendar(frm);
		getRecommendedEvents(frm);
		getAssignedActivities(frm);
		
		// Show the tables for existing Beneficiary
		frm.toggle_display('html_assigned_activities', true);
		frm.toggle_display('html_recommended_activities', true);
		
		// Show the messaging section for existing Beneficiary
		frm.toggle_display('missatgeria_section', true);
	}
}

// Removed renderPrescribeActivityUI to avoid Activities tab UI for prescribing

const openPrescribeDialog = (frm) => {
	const dialog = new frappe.ui.Dialog({
		title: __('Prescribe activity'),
		fields: [
			{
				fieldtype: 'Link',
				fieldname: 'activity',
				options: 'Activity',
				reqd: 1,
				label: __('Activity'),
				get_query: () => {
					try {
						if (frm._assignedActivitiesSet && frm._assignedActivitiesSet.size > 0) {
							return {
								filters: [
									['Activity', 'name', 'not in', Array.from(frm._assignedActivitiesSet)]
								]
							};
						}
					} catch (e) {}
					return {};
				}
			}
		],
		primary_action_label: __('Prescribe'),
		primary_action: function() {
			if (dialog.__prescribing_in_flight) {
				return;
			}
			const values = dialog.get_values();
			if (!values || !values.activity) return;

			dialog.__prescribing_in_flight = true;
			const primary_btn = dialog.get_primary_btn && dialog.get_primary_btn();
			if (primary_btn) {
				$(primary_btn).prop('disabled', true);
			}
			const data = JSON.stringify({ activity: values.activity, beneficiary: frm.doc.name });
			frappe.call({
				method: 'connectiam.connectiam.doctype.beneficiary_activity.beneficiary_activity.prescribe_activity_to_beneficiary',
				args: { data: data },
				btn: dialog.get_primary_btn(),
				freeze: true,
				freeze_message: __('Prescribing activity...'),
				always: function() {
					dialog.__prescribing_in_flight = false;
					if (primary_btn) {
						$(primary_btn).prop('disabled', false);
					}
				},
				callback: function(r) {
					if (r.message && r.message.error) {
						frappe.show_alert({ message: r.message.error, indicator: 'red' }, 5);
						return;
					}
					frappe.show_alert({ message: __('Activity prescribed successfully'), indicator: 'green' }, 3);
					// Refresh the tables and calendar
					getRecommendedEvents(frm);
					getAssignedActivities(frm);
					if (typeof calendar !== 'undefined' && calendar) {
						calendar.refetchEvents();
					}
					dialog.hide();
				}
			});
		}
	});
	
	dialog.show();
};

const openRecommendDialog = (frm) => {
	const dialog = new frappe.ui.Dialog({
		title: __('Recommend activity'),
		fields: [
			{
				fieldtype: 'Link',
				fieldname: 'activity',
				options: 'Activity',
				reqd: 1,
				label: __('Activity'),
				get_query: () => {
					try {
						if (frm._assignedActivitiesSet && frm._assignedActivitiesSet.size > 0) {
							return {
								filters: [
									['Activity', 'name', 'not in', Array.from(frm._assignedActivitiesSet)]
								]
							};
						}
					} catch (e) {}
					return {};
				}
			}
		],
		primary_action_label: __('Recommend'),
		primary_action: function() {
			const values = dialog.get_values();
			if (!values || !values.activity) return;

			const data = JSON.stringify({ activity: values.activity, beneficiary: frm.doc.name });
			frappe.call({
				method: 'connectiam.connectiam.doctype.beneficiary_activity.beneficiary_activity.recommend_activity_to_beneficiary',
				args: { data: data },
				callback: function(r) {
					if (r.message && r.message.error) {
						frappe.show_alert({ message: r.message.error, indicator: 'red' }, 5);
						return;
					}
					frappe.show_alert({ message: __('Activity recommended successfully'), indicator: 'green' }, 3);
					// Refresh the tables and calendar
					getRecommendedEvents(frm);
					getAssignedActivities(frm);
					if (typeof calendar !== 'undefined' && calendar) {
						calendar.refetchEvents();
					}
					dialog.hide();
				}
			});
		}
	});
	
	dialog.show();
};

let fixEventBugUndefineds = (frm) => {
	var events = $(frm.fields_dict['cal'].wrapper).find('.fc-time')
	events.each(function () {
		const text = $(this).text();
		$(this).html(text.replaceAll('undefined', ''))
	})
}

let fixCalendarBugUndefineds = (frm) => {
	var wrapper = $(frm.fields_dict['cal'].wrapper)
	const calendarTitle = wrapper.find('.fc-left').find('h2');
	const text = calendarTitle.text(); // this will get the text inside the h2 element
	calendarTitle.html(text.replaceAll('undefined', ''));
}

let renderGmaps = function (frm) {
	// Check if any address fields are present
	if (!frm.doc.address_line1) {
		$(frm.fields_dict['gmaps_html'].wrapper).html('');
		return;
	}

	let municipality_INE = frm.doc.municipality
	// Fetch municipality name if municipality INE code is available
	let municipality_name = "";
	if (municipality_INE) {
		frappe.db.get_value("Municipality", municipality_INE, "municipi_nom")
			.then(r => {
				if (r && r.message && r.message.municipi_nom) {
					municipality_name = r.message.municipi_nom;
					query = `${frm.doc.address_line1 ?? ""}, ${municipality_name}`;
				}
			})
			.catch(err => {
				console.error("Error fetching municipality name:", err);
			});
	}
	let query = `${frm.doc.address_line1 ?? ""} ${municipality_name ?? ""}`

	frappe.call({
		method: 'connectiam.api.settings_api.get_gmaps_api_key',
		callback: function (response) {
			if (response.message) {
				const gmapsKey = response.message;
				$(frm.fields_dict['gmaps_html'].wrapper).html(`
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
			} else {
				console.error("Google Maps API key not found in Connectiam Global Settings");
				$(frm.fields_dict['gmaps_html'].wrapper).html('<div class="alert alert-warning">Google Maps API key not configured</div>');
			}
		}
	});
}

var calendarTypes = ["activities", "events", "surveys"]
var calendar = undefined
// embed a fullcalendar in the calendar tab
let renderCalendar = async function (frm) {
	await frappe.require('assets/frappe/js/lib/fullcalendar/locale-all.js');
	frappe.require('assets/frappe/js/lib/fullcalendar/fullcalendar.min.js');
	frappe.require('assets/frappe/js/lib/fullcalendar/fullcalendar.min.css');


	var calendar_el = $(frm.fields_dict['cal'].wrapper);
	calendar_el.html('');

	calendar = new FullCalendar.Calendar(calendar_el, {
		// Calendar configuration
		defaultView: 'month',
		nowIndicator: true,
		timeFormat: 'h(:mm) a', //required to jump to another page
		firstDay: 1, // monday
		editable: true,
		displayEventEnd: true,
		// Make month view flexible to fit many events like calendar_view
		height: 'auto',
		contentHeight: 'auto',
		aspectRatio: 1.8,
		eventLimit: false,
		locale: frappe.boot.user.language || "es",

		// Calendar event functions
		events: async function (start, end, timezone, callback) {
			// called by the calendar when it needs events to draw. Pass them through the callback function
			const startdate = start.format("YYYY-MM-DD")
			const enddate = end.format("YYYY-MM-DD")

			let url = '/api/method/connectiam.api.calendar_api.get_beneficiary_calendar_events?beneficiary_id=' + frm.doc.name + "&startdate=" + startdate + "&enddate=" + enddate
			if (calendarTypes.length > 0)
				url += "&filters="

			calendarTypes.forEach(filter => {
				url += filter + "-"
			})

			const response = await fetch(url, {
				method: 'GET',
				headers: { 'Content-Type': 'application/json' },
			});

			const data = await response.json();
			console.log("Data: ", data)

			if (data.message)
				callback(data.message)
		},
		eventClick: function (calEvent, jsEvent, view) {
			jsEvent.preventDefault();
			jsEvent.stopPropagation();
			if (calEvent.activity_url) {
				window.open(calEvent.activity_url, '_blank');
			} else if (calEvent.survey_scheduling_id) {
				const scheduleId = calEvent.survey_scheduling_id;
				window.open(`/app/survey-scheduling/${encodeURIComponent(scheduleId)}`, '_blank');
			} else if (calEvent.event_url) {
				window.open(calEvent.event_url, '_blank');
			}
			return false;
		},
		viewRender: function (info) {
			// called when the calendar is rendered
			fixCalendarBugUndefineds(frm)
		},
		eventAfterAllRender: function (info) {
			fixEventBugUndefineds(frm)
		},
		// Add status badge on event items
		eventRender: function(calEvent, element) {
			try {
				// Allow multiline event blocks in month view
				element.addClass('fc-multiline-event');
				// Build line elements (4 lines now)
				const lineContainer = $('<div class="fc-custom-lines"></div>');
				const lineBadge = $('<div class="fc-line fc-line-badge" style="display:block; margin-bottom:1px;"></div>');
				const lineDoctype = $('<div class="fc-line fc-line-doctype" style="display:block; margin-bottom:1px;"></div>');
				const lineTitle = $('<div class="fc-line fc-line-title" style="display:block; font-weight:600; margin-bottom:1px; font-size:12px;"></div>');
				const lineTime = $('<div class="fc-line fc-line-time" style="display:block; opacity:0.8; font-size:11px;"></div>');

				// For surveys, use the badge line for survey title instead of status
				const isSurvey = calEvent.survey_scheduling_id || calEvent.className?.includes('Survey Scheduling');
				
				if (isSurvey) {
					// For surveys: Line 1 = Survey title, Line 2 = Doctype, Line 3 = Event title (only if different), Line 4 = Time
					const surveyTitle = calEvent.survey_title || calEvent.title || '';
					if (surveyTitle) {
						lineBadge.html(`<span style="font-weight:bold; color:white; font-size:12px;">${frappe.utils.escape_html(surveyTitle)}</span>`);
					}
				} else {
					// For activities/events: Line 1 = Status badge (if available)
					const statusObj = calEvent.status || {};
					const statusName = statusObj.name || '';
					const statusLabel = statusObj.display_name || '';
					if (statusLabel) {
						const colors = {
							'Accepted': '#66cf55',
							'Prescribed': '#f59e0b',
							'Joined': '#22c55e',
							'Scheduled': '#1d4ed8',
							'Active': '#2563eb'
						};
						const bg = colors[statusName] || (calEvent.backgroundColor || '#4b5563');
						const badge = $(`<span class="fc-status-badge" style="display:inline-block; padding:1px 6px; border-radius:10px; font-size:10px; line-height:14px; background:${bg}; color:#fff;">${frappe.utils.escape_html(statusLabel)}</span>`);
						lineBadge.append(badge);
					}
				}

				// Line 2: Doctype badge
				if (calEvent.doctype) {
					lineDoctype.html(`<span class=\"doctype-badge\" style=\"background: rgba(255,255,255,0.3); border-radius: 3px; padding: 1px 4px; font-size: 9px;\">${frappe.utils.escape_html(calEvent.doctype)}</span>`);
				}

				// Line 3: Title text only (avoid duplication for surveys)
				let titleText = calEvent.title || '';
				if (isSurvey) {
					// For surveys, only show title if it's different from survey_title
					const surveyTitle = calEvent.survey_title || '';
					if (titleText === surveyTitle) {
						titleText = ''; // Don't show duplicate title
					}
				}
				if (titleText) {
					lineTitle.html(`<span class=\"event-title-text\">${frappe.utils.escape_html(titleText)}</span>`);
				}

				// Line 4: Time line
				const start = calEvent.start;
				const end = calEvent.end;
				let timeText = '';
				try {
					if (start) {
						if (calEvent.allDay) {
							timeText = '';
						} else if (window.moment) {
							const s = window.moment(start);
							const e = end ? window.moment(end) : null;
							timeText = e ? `${s.format('HH:mm')} - ${e.format('HH:mm')}` : `${s.format('HH:mm')}`;
						}
					}
				} catch (e) { /* noop */ }
				if (timeText) lineTime.text(timeText);

				// Assemble 4 lines
				lineContainer.append(lineBadge);
				lineContainer.append(lineDoctype);
				lineContainer.append(lineTitle);
				lineContainer.append(lineTime);

				// Clear default title/time to avoid duplication and inject our layout
				const titleEl = element.find('.fc-title');
				if (titleEl && titleEl.length) {
					titleEl.empty();
					titleEl.append(lineContainer);
				} else {
					element.append(lineContainer);
				}

				// Hide default FullCalendar time display for all events to avoid duplication
				element.find('.fc-time').hide();

				// Tooltip improvement for surveys
				if (calEvent.survey_scheduling_id && calEvent.survey_launch_at) {
					try {
						const launchAt = calEvent.survey_launch_at;
						const isAllDay = !!calEvent.allDay;
						let display = '';
						if (isAllDay) {
							display = __('Scheduled survey');
						} else if (window.moment) {
							const m = window.moment(launchAt);
							display = m.isValid() ? __('Scheduled survey') + ' - ' + m.format('HH:mm') : __('Scheduled survey');
						}
						const currentTitle = element.attr('title') || '';
						element.attr('title', currentTitle ? (currentTitle + ' | ' + display) : display);
					} catch (e) { /* noop */ }
				}
			} catch (e) {
				console.error('Failed to render status/doctype badge', e);
			}
		},
		
		// Day click handler for creating new Calendar Events
		dayClick: function(date, jsEvent, view) {
			showCreateEventDialog(frm, date);
		},
	});

	calendar.render();
	fixCalendarBugUndefineds(frm);

	let events_label = __("Activities")
	let other_label = __("Surveys")
	let generic_events_label = __("Events")
	let print_label = __("Print Calendar")
	let portrait_label = __("Portrait")
	let landscape_label = __("Landscape")


	const legend_html = `
	<style>
		/* Make events in month view expand to fit multiple lines */
		.fc-multiline-event { height: auto !important; white-space: normal !important; overflow: visible !important; }
		.fc-day-grid-event .fc-content { white-space: normal !important; overflow: visible !important; }
		.fc-day-grid .fc-row { height: auto !important; }
		.fc-day-grid .fc-content-skeleton { height: auto !important; }
		ul.filter-list {
			display: flex;
			flex-wrap: wrap;
			justify-content: flex-start;
			padding-left: 20px;
		}

		ul.filter-list li {
			list-style-type: none;
			margin-right: 5%;
		}
		li.filteritem  {
			display: flex; 
			align-items: center; 
		}
		.filteritem span {
			color: white;
			font-weight: bold;
		}
	</style>

	<div class="calendar-toolbar" style="display:flex; align-items:center; gap:10px; padding: 4px 20px 10px 20px; justify-content:flex-end; width:100%;">
		<div class="btn-group">
			<button type="button" class="btn btn-default btn-sm dropdown-toggle" data-toggle="dropdown" aria-haspopup="true" aria-expanded="false">
				<i class="fa fa-print"></i> ${print_label} <span class="caret"></span>
			</button>
			<ul class="dropdown-menu dropdown-menu-right">
				<li><a href="#" class="print-portrait-item">${portrait_label}</a></li>
				<li><a href="#" class="print-landscape-item">${landscape_label}</a></li>
			</ul>
		</div>
	</div>

	<ul class ="filter-list">
		<li class="filteritem">
			<input type="checkbox" id="scales" name="scales" class="workflowcheck" checked>

			<span style="background-color: purple;display: inline-block; background-color: purple;border-radius:5px;">
				<span style="padding-left: 6px;padding-right: 6px;">
					${events_label}
				</span>
			</span>
		</li>

		<li class="filteritem">
			<input type="checkbox" id="scales" name="scales" class="eventscheck" checked>
			<span style="background-color: #4CAF50;display: inline-block; background-color: #4CAF50;border-radius:5px;">
				<span style="padding-left: 6px;padding-right: 6px;">
					${generic_events_label}
				</span>
			</span>
		</li>

		<li class="filteritem">
			<input type="checkbox" id="scales" name="scales" class="surveyscheck" checked>
			<span style="background-color: #2563eb;display: inline-block; background-color: #2563eb;border-radius:5px;">
				<span style="padding-left: 6px;padding-right: 6px;">
					${other_label}
				</span>
			</span>
		</li>
  	</ul>`

	$(frm.fields_dict['calendar_legend'].wrapper).html(legend_html);

	// Print dropdown handlers
	$(frm.fields_dict['calendar_legend'].wrapper).on('click', '.print-portrait-item', function (e) {
		e.preventDefault();
		printCalendarField(frm, 'portrait');
	});
	$(frm.fields_dict['calendar_legend'].wrapper).on('click', '.print-landscape-item', function (e) {
		e.preventDefault();
		printCalendarField(frm, 'landscape');
	});

	$(frm.fields_dict['calendar_legend'].wrapper).on('click', '.workflowcheck', function () {
		if (this.checked) {
			if (!calendarTypes.includes("activities")) {
				calendarTypes.push("activities")
			}
		}
		else
			calendarTypes = calendarTypes.filter(filterItem => filterItem !== "activities");

		calendar.refetchEvents()
	});

	$(frm.fields_dict['calendar_legend'].wrapper).on('click', '.eventscheck', function () {
		if (this.checked) {
			if (!calendarTypes.includes("events")) {
				calendarTypes.push("events")
			}
		}
		else
			calendarTypes = calendarTypes.filter(filterItem => filterItem !== "events");

		calendar.refetchEvents()
	});

	$(frm.fields_dict['calendar_legend'].wrapper).on('click', '.surveyscheck', function () {
		if (this.checked) {
			if (!calendarTypes.includes("surveys")) {
				calendarTypes.push("surveys")
			}
		}
		else
			calendarTypes = calendarTypes.filter(filterItem => filterItem !== "surveys");

		calendar.refetchEvents()
	});
}

function printCalendarField(frm, orientation) {
	try {
		const calWrapper = $(frm.fields_dict['cal'].wrapper);
		if (!calWrapper || calWrapper.length === 0) return;

		// Inject print stylesheet (overlay approach inspired by calendar_view)
		if (!document.getElementById('beneficiary-calendar-print-css')) {
			const style = document.createElement('style');
			style.id = 'beneficiary-calendar-print-css';
			style.textContent = `
				@media print {
					body > *:not(#beneficiary-calendar-print-overlay) { display: none !important; }
					#beneficiary-calendar-print-overlay { display: block !important; }
					* { -webkit-print-color-adjust: exact !important; print-color-adjust: exact !important; }
					html, body { margin: 0 !important; padding: 0 !important; }
					#beneficiary-calendar-print-overlay .print-root { display: block !important; }
					/* Expand calendar for print */
					#beneficiary-calendar-print-overlay .fc { width: 100% !important; max-width: 100% !important; }
					#beneficiary-calendar-print-overlay .fc table { width: 100% !important; table-layout: fixed; border-collapse: collapse !important; }
					/* Hide FC toolbars in print */
					#beneficiary-calendar-print-overlay .fc-toolbar, 
					#beneficiary-calendar-print-overlay .fc-header-toolbar { display: none !important; }
					/* Remove scroll clipping */
					#beneficiary-calendar-print-overlay .fc-scroller { overflow: visible !important; height: auto !important; }
					#beneficiary-calendar-print-overlay .fc-view, 
					#beneficiary-calendar-print-overlay .fc-view-container, 
					#beneficiary-calendar-print-overlay .fc-day-grid, 
					#beneficiary-calendar-print-overlay .fc-time-grid, 
					#beneficiary-calendar-print-overlay .fc-view-harness { height: auto !important; }
					/* Avoid splitting weeks */
					#beneficiary-calendar-print-overlay .fc-row, 
					#beneficiary-calendar-print-overlay .fc-content-skeleton { page-break-inside: avoid !important; break-inside: avoid !important; }
					/* Enforce visible borders: v3 */
					#beneficiary-calendar-print-overlay .fc-unthemed td,
					#beneficiary-calendar-print-overlay .fc-unthemed th,
					#beneficiary-calendar-print-overlay .fc td,
					#beneficiary-calendar-print-overlay .fc th { border: 1px solid #000 !important; }
					#beneficiary-calendar-print-overlay .fc-day-grid .fc-row { min-height: 6.5em !important; }
					/* Enforce visible borders: v4/v5 */
					#beneficiary-calendar-print-overlay .fc .fc-scrollgrid,
					#beneficiary-calendar-print-overlay .fc .fc-scrollgrid table { border-collapse: collapse !important; }
					#beneficiary-calendar-print-overlay .fc .fc-scrollgrid,
					#beneficiary-calendar-print-overlay .fc .fc-scrollgrid td,
					#beneficiary-calendar-print-overlay .fc .fc-scrollgrid th { border: 1px solid #000 !important; }
					#beneficiary-calendar-print-overlay .fc .fc-daygrid-day,
					#beneficiary-calendar-print-overlay .fc .fc-col-header-cell { border: 1px solid #000 !important; }
				}`;
			document.head.appendChild(style);
		}

		// Inject or update orientation stylesheet (@page size)
		let orientEl = document.getElementById('beneficiary-calendar-print-orientation');
		if (!orientEl) {
			orientEl = document.createElement('style');
			orientEl.id = 'beneficiary-calendar-print-orientation';
			document.head.appendChild(orientEl);
		}
		try {
			const safe = (orientation === 'landscape') ? 'landscape' : 'portrait';
			orientEl.textContent = `@media print { @page { size: A4 ${safe}; margin: 10mm; } }`;
		} catch(e) { /* noop */ }

		// Remove old overlay if present
		const existing = document.getElementById('beneficiary-calendar-print-overlay');
		if (existing) existing.remove();

		// Build overlay and clone calendar
		const overlay = document.createElement('div');
		overlay.id = 'beneficiary-calendar-print-overlay';
		const root = document.createElement('div');
		root.className = 'print-root';
		// Optional title: current month text from calendar header if present
		const titleEl = document.createElement('h2');
		titleEl.id = 'beneficiary-calendar-print-title';
		titleEl.style.display = 'block';
		titleEl.style.margin = '8px 0';
		titleEl.style.fontSize = '16pt';
		titleEl.style.fontWeight = '600';
		try {
			const hdr = calWrapper.find('.fc-left h2, .fc-center h2').first().text() || '';
			titleEl.textContent = hdr;
		} catch(e) { /* noop */ }
		const clone = calWrapper.clone(true, true);
		// Ensure clone takes full width
		clone.css({ width: '100%' });
		root.appendChild(titleEl);
		root.appendChild(clone[0]);
		overlay.appendChild(root);
		document.body.appendChild(overlay);

		// Trigger print
		setTimeout(function() {
			window.print();
			setTimeout(function() { try { overlay.remove(); } catch(e) {} }, 500);
		}, 60);
	} catch (e) {
		if (console && console.error) console.error('Error printing calendar', e);
	}
}

function showCreateEventDialog(frm, date) {
	// Format the date for display
	const formattedDate = date.format('YYYY-MM-DD');
	const displayDate = date.format('dddd, MMMM Do YYYY');
	
	// Create dialog with Calendar Event creation option only
	const dialog = new frappe.ui.Dialog({
		title: __('Create New Calendar Event'),
		fields: [
			{
				fieldtype: 'HTML',
				fieldname: 'date_info',
				options: `<div style="text-align: center; margin-bottom: 15px;">
					<h5>${__('Selected Date')}: ${displayDate}</h5>
				</div>`
			},
			{
				fieldtype: 'Section Break'
			},
			{
				fieldtype: 'HTML',
				fieldname: 'beneficiary_info',
				options: `<div style="text-align: center; margin-bottom: 15px;">
					<p style="color: #666;">${__('This event will be associated with beneficiary')}: <strong>${frm.doc.name}</strong></p>
				</div>`
			},
			{
				fieldtype: 'HTML',
				fieldname: 'options',
				options: `
					<div style="display: flex; gap: 15px; justify-content: center; flex-wrap: wrap;">
						<button class="btn btn-success create-event-btn" style="min-width: 200px; padding: 15px;">
							<i class="fa fa-calendar"></i>
							${__('Create Calendar Event')}
						</button>
					</div>
				`
			}
		],
		primary_action_label: __('Cancel'),
		primary_action: function() {
			dialog.hide();
		}
	});
	
	// Add click handler for the create event button
	dialog.$wrapper.on('click', '.create-event-btn', function() {
		dialog.hide();
		createNewEventForBeneficiary(frm, formattedDate);
	});
	
	dialog.show();
}

function createNewEventForBeneficiary(frm, date) {
	// Create moment objects for start and end times
	const startMoment = moment(date + ' 09:00:00');
	const endMoment = moment(date + ' 10:00:00');
	
	// Apply timezone offset like Frappe's calendar does
	startMoment._offset = moment(startMoment).tz(frappe.sys_defaults.time_zone)._offset;
	endMoment._offset = moment(endMoment).tz(frappe.sys_defaults.time_zone)._offset;
	
	// Convert to system datetime format that Frappe expects
	const systemStartDateTime = frappe.datetime.convert_to_system_tz(startMoment.locale("en"));
	const systemEndDateTime = frappe.datetime.convert_to_system_tz(endMoment.locale("en"));
	
	// Navigate to new Calendar Event form with the selected date and beneficiary
	frappe.new_doc('Calendar Event', {
		starts_on: systemStartDateTime,
		ends_on: systemEndDateTime,
		beneficiary: frm.doc.name
	});
}

let checkPassportCode = function (passportNumber) {

	if (passportNumber.length !== 9) {
		return false;
	}

	let series = passportNumber.substring(0, 2);
	let passportNum = passportNumber.substring(2, 8);
	let checkDigit = passportNumber.charAt(8);

	if (!/^[A-Z]{2}$/.test(series) || !/^\d{6}$/.test(passportNum) || !/^[A-Z]$/.test(checkDigit)) {
		return false;
	}

	return true
}

let checkNIECode = function (nieCode) {
	let valid = false;

	if (nieCode.length != 9)
		return valid

	if (nieCode) {
		let firstChar = nieCode.charAt(0).toUpperCase();
		let number = nieCode.substring(1, nieCode.length - 1);
		let nieLetter = nieCode.charAt(nieCode.length - 1).toUpperCase();

		if (isNaN(firstChar) && isNaN(nieLetter)) {
			valid = true;
		}
	}

	return valid;
}

const renderAge = (frm) => {
	$(frm.fields_dict['age_html'].wrapper).html(`<div style="padding-left: 5px; padding-top: 5px; padding-bottom: 5px; margin-bottom: 20px; border-radius: 10px; background-color: #a5d6a7; color: #383838;">${__('Age')} : ${getAge(frm.doc.dob)}</div>`);
}

frappe.ui.form.on('Beneficiary', 'dob', function (frm) {
	if (frm.doc.dob) {
		let today = new Date();
		let birthDate = new Date(frm.doc.dob);
		if (today < birthDate) {
			frappe.msgprint(__('Please, pick a valid birth date'));
			frappe.model.set_value(frm.doctype, frm.docname, 'dob', '');
		} else {
			let age_str = getAge(frm.doc.dob);
			renderAge(frm)
		}
	} else {
		$(frm.fields_dict['age_html'].wrapper).html('');
	}
});

let getAge = function (birth) {
	let ageMS = Date.parse(Date()) - Date.parse(birth);
	let age = new Date();
	age.setTime(ageMS);
	let years = age.getFullYear() - 1970;
	return `${years} ${__('Years')} ${age.getMonth()} ${__('Months')} ${age.getDate()} ${__('Days')}`;
};


const getRecommendedEvents = (frm) => {
	frappe.call({
		doc: frm.doc,
		method: 'get_recommended_activities',
		callback: function (data) {
			if (!data.exc) {
				initHtmlRecommendedActivitiesTable(frm, data.message.activities)
			}
		},
		error: function (error) {
			console.log(error)
			frappe.msgprint(__(error));
		}
	});
}


// Helper to format dates as dd-mm-yyyy HH:mm (Spanish format)
const formatDateEs = (value) => {
    if (!value) return '';
    try {
        const mlib = (typeof window !== 'undefined' && window.moment) ? window.moment : (typeof moment !== 'undefined' ? moment : null);
        if (mlib) {
            const m = mlib(value, [
                'YYYY-MM-DD HH:mm:ss',
                'YYYY-MM-DDTHH:mm:ssZ',
                'YYYY-MM-DDTHH:mm:ss.SSSZ',
                mlib.ISO_8601,
                'YYYY-MM-DD'
            ], true);
            if (m.isValid()) return m.format('DD-MM-YYYY HH:mm');
        }

        // Fallback manual parsing
        const s = String(value);
        const parts = s.split(/[T ]/);
        const datePart = parts[0] || '';
        const timePartFull = parts[1] || '';
        const [y, m, d] = datePart.split('-');
        const hhmm = timePartFull ? (timePartFull.split(':').slice(0, 2).join(':')) : '';
        if (y && m && d) return `${d}-${m}-${y}${hhmm ? ' ' + hhmm : ''}`;
        return s;
    } catch (e) {
        return String(value);
    }
};


const initHtmlAssignedActivitiesTable = (frm, activities) => {
	let table = $('<table class="form-group grid-field form-grid" style="width: 100%";>');
	let tableHead = $('<thead class="grid-heading-row">');
	let tableBody = $('<tbody class="grid-body">');

	// Create header row
	let headerRow = $('<tr class="grid-heading-row">');
	headerRow.append($('<th class="col grid-static-col col-xs-4">').text(__('Title')));
	headerRow.append($('<th class="col grid-static-col col-xs-3">').text(__('📅 Activity Date')));
	headerRow.append($('<th class="col grid-static-col col-xs-2">').text(__('Status')));
	headerRow.append($('<th class="col grid-static-col col-xs-1">').text(__('Attendance')));
	headerRow.append($('<th class="col grid-static-col col-xs-2">').text(__('Action')));
	tableHead.append(headerRow);

	activities.forEach(it => {
		let dataRow = $('<tr class="grid-row">');
		dataRow.append($('<td class="col grid-static-col col-xs-4">').html(`<a class="text-primary" style="text-decoration: underline; cursor: pointer;" href="/app/activity/${it.activity}">${it.title}</a>`));
		dataRow.append($('<td class="col grid-static-col col-xs-3">').text(formatDateEs(it.start_date)));
		dataRow.append($('<td class="col grid-static-col col-xs-2">').text(__(it.status || '')));
		const attendanceHtml = (it.attendance_status === 'Absent')
			? `${__('Absent')}<div class="text-muted" style="font-size: 11px;">${__(it.absence_reason || 'Unknown reason')}</div>`
			: __(it.attendance_status || 'Unknown');
		dataRow.append($('<td class="col grid-static-col col-xs-1">').html(attendanceHtml));

		const button = getUnregisterButton(it.activity, frm.doc.name, frm);
		dataRow.append($('<td class="col grid-static-col col-xs-2" style="vertical-align: middle;">').append(button));
		tableBody.append(dataRow);
	});

	table.append(tableHead);
	table.append(tableBody);
	const wrapper = $(frm.fields_dict['html_assigned_activities'].wrapper)
	wrapper.html('')
	wrapper.append(`<label class="control-label" style="font-size: 130%;">${__("Assigned activities")}<label>`)
	
	if (!activities || activities.length === 0) {
		wrapper.append(`
			<div class="alert alert-info" style="margin-top: 8px;">
				${__("No activities are currently assigned.")}
			</div>
		`);
		return;
	}
	
	wrapper.append(table);

	// enable vertical borders
	$('table').css('border-collapse', 'collapse');
	$('td, th').css('border', '1px solid var(--table-border-color)');
}

// Add new function to create unregister button
const getUnregisterButton = (id, beneficiary, frm) => {
	let button = $("<button></button>");
	button.text("➖ " + __("Unregister"));
	button.attr("id", id);

	button.addClass("btn btn-xs btn-danger");
	button.css({
		"display": "block",
		"margin": "0 auto",
		"width": "100%",
	});

	button.click(function () {
		let clickedBtnID = $(this).attr("id");
		unregisterBeneficiaryFromActivity(clickedBtnID, beneficiary, frm);
	});
	return button;
}

// Add new function to handle unregistry
const unregisterBeneficiaryFromActivity = (activity_name, beneficiary, frm) => {
	frappe.confirm(
		__('Are you sure you want to unregister the beneficiary from this activity?'),
		() => {
			const data = JSON.stringify({ "activity": activity_name, "beneficiary": beneficiary })
			frappe.call({
				method: "connectiam.connectiam.doctype.beneficiary_activity.beneficiary_activity.unregister_beneficiary_from_activity",
				args: { "data": data },
				callback: function (r, rt) {
					if (r.message && r.message.error) {
						frappe.show_alert({
							message: r.message.error,
							indicator: 'red'
						}, 5);
						console.log(r.message.error);
					}
					else {
						frappe.show_alert({
							message: __('Beneficiary unregistered from the activity successfully'),
							indicator: 'green'
						}, 3);

						// Refresh the tables and calendar
						getRecommendedEvents(frm);
						getAssignedActivities(frm);
						calendar.refetchEvents()
					}
				}
			})
		}
	)
}


const initHtmlRecommendedActivitiesTable = (frm, activities) => {
	let table = $('<table class="form-group grid-field form-grid" style="width: 100%";>');
	let tableHead = $('<thead class="grid-heading-row">');
	let tableBody = $('<tbody class="grid-body">');

	// Create header row
	let headerRow = $('<tr class="grid-heading-row">');
	headerRow.append($('<th class="col grid-static-col col-xs-4 ">').text(__('Title')));
	headerRow.append($('<th class="col grid-static-col col-xs-3 ">').text(__('Matching interests')));
	headerRow.append($('<th class="col grid-static-col col-xs-2 ">').text(__('📅 Date')));
	headerRow.append($('<th class="col grid-static-col col-xs-1 ">').text(__('Available places')));
	headerRow.append($('<th class="col grid-static-col col-xs-3 ">').text('Action'));
	tableHead.append(headerRow);

	activities.forEach(it => {
		let dataRow = $('<tr class="grid-row">');
		dataRow.append($('<td class="col grid-static-col col-xs-4 ">').html(`<a class="text-primary" style="text-decoration: underline; cursor: pointer;" href="/app/activity/${it.activity}">${it.title}</a>`));
		dataRow.append($('<td class="col grid-static-col col-xs-3 ">').text(it.interests));
		dataRow.append($('<td class="col grid-static-col col-xs-2 ">').text(formatDateEs(it.start_date)));
		const availableText = (it.available_places === '-' || it.available_places === null || it.available_places === undefined) ? __('No limit') : it.available_places;
		dataRow.append($('<td class="col grid-static-col col-xs-1 ">').text(availableText));

		const recommendButton = getRecommendButton(it.activity, frm.doc.name, frm);
		const prescribeButton = getPrescribeButton(it.activity, frm.doc.name, frm);
		const btnCell = $('<td class="col grid-static-col col-xs-1 " style="vertical-align: middle;">');
		btnCell.append(recommendButton);
		btnCell.append($('<div style="height:6px;"></div>'));
		btnCell.append(prescribeButton);
		dataRow.append(btnCell);
		tableBody.append(dataRow);
	});

	table.append(tableHead);
	table.append(tableBody);
	const wrapper = $(frm.fields_dict['html_recommended_activities'].wrapper)
	wrapper.html('')
	wrapper.append(`<label class="control-label" style="font-size: 130%;">${__("Activities with matching interests")}<label>`)
	
	if (!activities || activities.length === 0) {
		wrapper.append(`
			<div class="alert alert-info" style="margin-top: 8px;">
				${__("No matching activities found right now. Try adjusting hobbies or check back later.")}
			</div>
		`);
		return;
	}
	
	wrapper.append(table);

	// enable vertical borders
	$('table').css('border-collapse', 'collapse');
	$('td, th').css('border', '1px solid var(--table-border-color)');

}

const getRecommendButton = (id, beneficiary, frm) => {
	let button = $("<button></button>");
	button.text("➕ " + __("Recommend")); 
	button.attr("id", id);

	button.addClass("btn btn-xs btn-success");
	button.css({
		"display": "block",
		"margin": "0 auto",
		"width": "100%",
	});

	button.click(function () {
		const clickedBtnID1 = $(this).attr("id");
		const key = `${clickedBtnID1}::${beneficiary}::recommend`;
		frm._inFlightBA = frm._inFlightBA || new Set();
		if (frm._inFlightBA.has(key)) return;
		frm._inFlightBA.add(key);
		const btnEl = this;
		btnEl.disabled = true;
		recommendActivityToThisBeneficiary(clickedBtnID1, beneficiary, frm, () => {
			frm._inFlightBA.delete(key);
			btnEl.disabled = false;
		});
	});
	return button;
}


const getPrescribeButton = (id, beneficiary, frm) => {
	let button = $("<button></button>");
	button.text("🩺 " + __("Prescribe"));
	button.attr("id", id);

	button.addClass("btn btn-xs btn-warning");
	button.css({
		"display": "block",
		"margin": "0 auto",
		"width": "100%",
	});

	button.click(function () {
		const clickedBtnID = $(this).attr("id");
		const key = `${clickedBtnID}::${beneficiary}::prescribe`;
		frm._inFlightBA = frm._inFlightBA || new Set();
		if (frm._inFlightBA.has(key)) return;
		frm._inFlightBA.add(key);
		const btnEl = this;
		btnEl.disabled = true;
		prescribeActivityToThisBeneficiary(clickedBtnID, beneficiary, frm, () => {
			frm._inFlightBA.delete(key);
			btnEl.disabled = false;
		});
	});
	return button;
}


const getAssignedActivities = (frm) => {
	frappe.call({
		doc: frm.doc,
		method: 'get_assigned_activities',
		callback: function (data) {
			if (!data.exc) {
				const assignedList = (data.message && data.message.assigned_activities) ? data.message.assigned_activities : [];
				frm._assignedActivitiesSet = new Set((assignedList || []).map(it => it.activity));
				initHtmlAssignedActivitiesTable(frm, assignedList)
			}
		},
		error: function (error) {
			// handle errors
			console.log(error)
			frappe.msgprint(__(error));
		}
	});
}

const recommendActivityToThisBeneficiary = (activity_name, beneficiary, frm, doneCb) => {
	const data = JSON.stringify({ "activity": activity_name, "beneficiary": beneficiary })
	frappe.call({
		method: "connectiam.connectiam.doctype.beneficiary_activity.beneficiary_activity.recommend_activity_to_beneficiary",
		args: { "data": data },
		callback: function (r, rt) {
			if (r.message && r.message.error) {
				// Show capacity error message in a more user-friendly way
				frappe.show_alert({
					message: r.message.error,
					indicator: 'red'
				}, 5);
				console.log(r.message.error);
			}
			else {
				// Show success message
				frappe.show_alert({
					message: __('Activity assigned successfully'),
					indicator: 'green'
				}, 3);

				// Refresh the tables and calendar
				getRecommendedEvents(frm);
				getAssignedActivities(frm);
				calendar.refetchEvents()
			}
			if (typeof doneCb === 'function') doneCb();
		}
	})
}

const prescribeActivityToThisBeneficiary = (activity_name, beneficiary, frm, doneCb) => {
	const data = JSON.stringify({ "activity": activity_name, "beneficiary": beneficiary })
	frappe.call({
		method: "connectiam.connectiam.doctype.beneficiary_activity.beneficiary_activity.prescribe_activity_to_beneficiary",
		args: { "data": data },
		callback: function (r, rt) {
			if (r.message && r.message.error) {
				frappe.show_alert({
					message: r.message.error,
					indicator: 'red'
				}, 5);
				console.log(r.message.error);
			}
			else {
				frappe.show_alert({
					message: __('Activity prescribed successfully'),
					indicator: 'green'
				}, 3);

				getRecommendedEvents(frm);
				getAssignedActivities(frm);
				calendar.refetchEvents()
			}
			if (typeof doneCb === 'function') doneCb();
		}
	})
}






