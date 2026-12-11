frappe.pages['calendar_view'].on_page_load = function(wrapper) {
	var page = frappe.ui.make_app_page({
		parent: wrapper,
		title: 'Calendar View',
		single_column: true
	});

	// Variables
	var calendarTypes = ["activities", "events", "surveys", "other"];
	var calendar = undefined;
	
	// Initialize the page
	initCalendarPage(page);

	function initCalendarPage(page) {
		// Add custom CSS for calendar responsiveness
		if (!document.getElementById('calendar-custom-css')) {
			const style = document.createElement('style');
			style.id = 'calendar-custom-css';
			style.textContent = `
				.frappe-card {
					box-sizing: border-box;
				}
				
				#calendar-view-cal {
					box-sizing: border-box;
				}
				
				#calendar-view-cal .fc-view-container {}
				
				#calendar-view-cal .fc-view {}
				
				#calendar-view-cal .fc-day-grid-container {}
				
				/* Ensure calendar table fits within container */
				#calendar-view-cal .fc-view table {
					width: 100% !important;
					table-layout: fixed;
				}
				
				/* Make calendar responsive */
				@media (max-width: 768px) {
					#calendar-view-cal {}
					
					.frappe-card {
						margin: 5px !important;
					}
					
					.frappe-card-body {
						padding: 10px !important;
					}
				}
				
				/* Print styles: preserve colors and improve layout */
				@media print {
					/* Only show the print overlay (added as direct child of body before printing) */
					body > *:not(#calendar-print-overlay) { display: none !important; }
					#calendar-print-overlay { display: block !important; }
					
					* { -webkit-print-color-adjust: exact !important; print-color-adjust: exact !important; }
					body { -webkit-print-color-adjust: exact !important; print-color-adjust: exact !important; }
					html, body { margin: 0 !important; padding: 0 !important; }
					
					/* Expand calendar and container */
					#calendar-print-overlay #calendar-view-cal {
						height: auto !important;
						overflow: visible !important;
					}
					
					/* Hide non-essential UI */
					.filter-legend, .filter-items, .page-actions, .page-toolbar, .breadcrumb, .navbar, .page-head, .page-sidebar { display: none !important; }
					/* Ensure our print root block participates in layout */
					#calendar-print-root { display: block !important; }
					
					/* Print-only title styling */
					#calendar-print-overlay #calendar-print-title { display: block !important; margin-bottom: 8px !important; font-size: 16pt !important; font-weight: 600 !important; position: static !important; }
					
					/* Hide FullCalendar toolbar entirely in print; we show a custom title */
					#calendar-print-overlay #calendar-view-cal .fc-toolbar { display: none !important; }
					#calendar-print-overlay #calendar-view-cal { position: static !important; }
					/* Avoid splitting weeks across pages where possible */
					#calendar-print-overlay #calendar-view-cal .fc-row { page-break-inside: avoid !important; break-inside: avoid !important; }
					#calendar-print-overlay #calendar-view-cal .fc-content-skeleton { page-break-inside: avoid !important; break-inside: avoid !important; }
					
					/* Ensure grid/table borders are visible in print */
					#calendar-print-overlay #calendar-view-cal .fc thead th,
					#calendar-print-overlay #calendar-view-cal .fc tbody td {
						border: 1px solid #000 !important;
					}
					
					/* Event appearance for print */
					#calendar-view-cal .fc-event {
						-webkit-print-color-adjust: exact !important;
						print-color-adjust: exact !important;
						box-shadow: none !important;
						border-width: 1px !important;
					}
				}
			`;
			document.head.appendChild(style);
		}

		// Add a dedicated print stylesheet container for dynamic orientation
		if (!document.getElementById('calendar-print-orientation')) {
			const orientationStyle = document.createElement('style');
			orientationStyle.id = 'calendar-print-orientation';
			document.head.appendChild(orientationStyle);
		}

		// Use Frappe's page.main for content
		page.main.html(`
			<div class="frappe-card" style="margin: 0px;">
				<div class="frappe-card-body" style="padding: 20px;">
					<!-- Print Root: contains only elements we want to print -->
					<div id="calendar-print-root">
						<!-- Print-only title (hidden on screen) -->
						<h2 id="calendar-print-title" style="display:none;"></h2>
						<!-- Calendar Container -->
						<div id="calendar-container" style="width: 100%;">
							<div id="calendar-view-cal" style="width: 100%;"></div>
						</div>
					</div>

					<!-- Calendar Legend (screen only) -->
					<div id="calendar-legend" style="margin-top: 5px;"></div>
				</div>
			</div>
		`);

		// Add visible Print primary dropdown with orientation options
		try {
			var print_group = '🖨️ ' + __('Print');
			page.add_inner_button(__('Portrait'), function () { printCalendar('portrait'); }, print_group);
			page.add_inner_button(__('Landscape'), function () { printCalendar('landscape'); }, print_group);
		} catch (e) { /* noop */ }

		// Wait for DOM to be ready, then render calendar
		setTimeout(() => {
			renderCalendar(page);
		}, 300);
	}

	async function renderCalendar(page) {
		try {
			// Load FullCalendar dependencies using the same pattern as Frappe
			await frappe.require([
				'assets/frappe/js/lib/fullcalendar/fullcalendar.min.css',
				'assets/frappe/js/lib/fullcalendar/fullcalendar.min.js'
			]);

			// Load locale if needed
			if (frappe.boot.user.language && frappe.boot.user.language !== 'en') {
				await frappe.require('assets/frappe/js/lib/fullcalendar/locale-all.js');
			}

			// Ensure moment.js is available through FullCalendar
			if (!window.moment && $.fullCalendar && $.fullCalendar.moment) {
				window.moment = $.fullCalendar.moment;
			}

			// Get the calendar container using page.main
			var $calendar_el = page.main.find('#calendar-view-cal');
			
			// Make sure element exists
			if (!$calendar_el.length) {
				console.error('Calendar element not found');
				return;
			}

			// Clear any existing content
			$calendar_el.empty();

			// Calendar options object - using FullCalendar v3 syntax
			var cal_options = {
			
				defaultView: 'month',
				nowIndicator: true,
				timeFormat: 'h(:mm) a', //required to jump to another page
				firstDay: 1, // monday
				editable: true,
				droppable: true,
				dragRevertDuration: 300,
				displayEventEnd: true,
				height: 'auto', // Let the calendar expand naturally
				aspectRatio: 1.8, // Better aspect ratio for responsiveness
				locale: frappe.boot.user.language || "es",
				
				// Event source function
				events: function(start, end, timezone, callback) {
					loadCalendarEvents(start, end, callback);
				},
				
				// Event click handler
				eventClick: function(calEvent, jsEvent, view) {
					jsEvent.preventDefault();
					
					// Handle different doctypes
					if (calEvent.activity_id) {
						frappe.set_route('Form', 'Activity', calEvent.activity_id);
					} else if (calEvent.event_id) {
						frappe.set_route('Form', 'Calendar Event', calEvent.event_id);
					} else if (calEvent.survey_scheduling_id) {
						frappe.set_route('Form', 'Survey Scheduling', calEvent.survey_scheduling_id);
					} else if (calEvent.doctype) {
						// Fallback: try to determine the route from doctype
						if (calEvent.doctype === 'Activity' || calEvent.doctype === _('Activity')) {
							frappe.set_route('Form', 'Activity', calEvent.id);
						} else if (calEvent.doctype === 'Event' || calEvent.doctype === _('Event')) {
							// Remove 'event_' prefix if present
							const eventId = calEvent.id.startsWith('event_') ? calEvent.id.substring(6) : calEvent.id;
							frappe.set_route('Form', 'Calendar Event', eventId);
						} else if (calEvent.doctype === 'Survey Scheduling' || calEvent.doctype === _('Survey Scheduling')) {
							// Remove 'survey_sched_' prefix if present
							const scheduleId = calEvent.id.startsWith('survey_sched_') ? calEvent.id.substring(13) : calEvent.id;
							frappe.set_route('Form', 'Survey Scheduling', scheduleId);
						}
					}
					
					return false;
				},

				// Day click handler for creating new documents
				dayClick: function(date, jsEvent, view) {
					showCreateDocumentDialog(date);
				},

				// Event drop handler for updating documents when dragged
				eventDrop: function(event, delta, revertFunc) {
					updateEventDate(event, delta, revertFunc);
				},

				// Event resize handler for updating end dates
				eventResize: function(event, delta, revertFunc) {
					updateEventDuration(event, delta, revertFunc);
				},

				// View render callback
				viewRender: function(view, element) {
					// called when the calendar is rendered
					fixCalendarBugUndefineds(page);
					fixEventBugUndefineds(page);
					
					// Force a re-render to ensure days are properly displayed
					setTimeout(() => {
						// Force FullCalendar to re-render completely
						if (calendar) {
							calendar.fullCalendar('rerenderEvents');
						}
						fixCalendarBugUndefineds(page);
						fixEventBugUndefineds(page);
					}, 100);
				},

				// After all events render
				eventAfterAllRender: function(view) {
					fixEventBugUndefineds(page);
					fixCalendarBugUndefineds(page);
				},
				
				// After events are loaded
				eventAfterRender: function(event, element, view) {
					fixEventBugUndefineds(page);
					fixCalendarBugUndefineds(page);
					
					// Improve tooltip for scheduled survey occurrences
					if (event.survey_scheduling_id && event.survey_launch_at) {
						try {
							var launchAt = event.survey_launch_at;
							var isAllDay = !!event.allDay;
							var display = '';
							if (isAllDay) {
								display = __('Scheduled survey');
							} else {
								var m = ($.fullCalendar && $.fullCalendar.moment) ? $.fullCalendar.moment(launchAt) : null;
								display = m && m.isValid() ? __('Scheduled survey') + ' - ' + m.format('HH:mm') : __('Scheduled survey');
							}
							var currentTitle = element.attr('title') || '';
							element.attr('title', currentTitle ? (currentTitle + ' | ' + display) : display);
						} catch(e) { /* noop */ }
					}
				},
				
				// Custom event rendering to show doctype
				eventRender: function(event, element) {
					// Add doctype badge to the event
					if (event.doctype) {
						// For month view, add a small badge
						if (calendar && calendar.fullCalendar('getView').name === 'month') {
							element.find('.fc-title').prepend(`<span class="doctype-badge" style="background: rgba(255,255,255,0.3); border-radius: 3px; padding: 1px 4px; font-size: 10px; margin-right: 4px;">${event.doctype}</span>`);
						} else {
							// For week/day view, add as subtitle
							element.find('.fc-title').after(`<div class="doctype-subtitle" style="font-size: 11px; opacity: 0.8; font-style: italic;">${event.doctype}</div>`);
						}
					}
					
					// Add status if available
					if (event.status && event.status.display_name) {
						element.attr('title', `${event.title} - Status: ${event.status.display_name}`);
					}
					
					return element;
				},
				
				// When loading events
				loading: function(bool) {
					if (!bool) { // finished loading
						fixCalendarBugUndefineds(page);
						fixEventBugUndefineds(page);
					}
				}
			};

			// Initialize FullCalendar using jQuery plugin (v3 syntax)
			$calendar_el.fullCalendar(cal_options);
			calendar = $calendar_el;

			// Attach print helper functions onto page for reuse
			page.printCalendar = printCalendar;
			
			// Add click handlers for navigation buttons to force refresh
			$calendar_el.on('click', '.fc-prev-button, .fc-next-button', function() {
				setTimeout(() => {
					fixCalendarBugUndefineds(page);
					fixEventBugUndefineds(page);
				}, 200);
			});
			
			// Call fix functions immediately
			fixCalendarBugUndefineds(page);
			fixEventBugUndefineds(page);
			
			// Set up periodic fix for undefined strings (FullCalendar v3 is buggy)
			var undefinedFixInterval = setInterval(() => {
				fixCalendarBugUndefineds(page);
				fixEventBugUndefineds(page);
			}, 2000); // Run every 2 seconds
			
			// Store interval reference to clear it if needed
			page.undefinedFixInterval = undefinedFixInterval;
			
			// Setup legend after calendar is rendered
			renderCalendarLegend(page);
			// Fix again after legend
			fixCalendarBugUndefineds(page);
			fixEventBugUndefineds(page);

		} catch (error) {
			console.error("Error in renderCalendar:", error);
			page.main.find('#calendar-view-cal').html('<div class="alert alert-danger">Error loading calendar: ' + error.message + '</div>');
		}
	}

	// Injects @page orientation and triggers window.print()
	function printCalendar(orientation) {
		try {
			var styleEl = document.getElementById('calendar-print-orientation');
			if (styleEl) {
				var safeOrientation = (orientation === 'landscape') ? 'landscape' : 'portrait';
				styleEl.textContent = `@media print { @page { size: A4 ${safeOrientation}; margin: 10mm; } }`;
			}
			// Set print title to current month/year in user's language
			try {
				var locale = (frappe.boot && frappe.boot.user && frappe.boot.user.language) ? frappe.boot.user.language : 'en';
				var currentDate = (calendar && calendar.fullCalendar) ? calendar.fullCalendar('getDate') : (window.moment ? window.moment() : null);
				if (currentDate && currentDate.locale) { currentDate.locale(locale); }
				var monthTitle = currentDate ? currentDate.format('MMMM YYYY') : '';
				var titleEl = document.getElementById('calendar-print-title');
				if (titleEl) { titleEl.textContent = monthTitle || ''; }
				// Temporarily set document title so browser header (if enabled) shows month name
				var originalTitle = document.title;
				document.title = monthTitle || originalTitle;
				// Restore after print dialog opens
				setTimeout(function(){ document.title = originalTitle; }, 1500);
			} catch(e2) { /* noop */ }
			// Build a print-only overlay to avoid blank first page due to hidden ancestors
			var existingOverlay = document.getElementById('calendar-print-overlay');
			if (existingOverlay) { existingOverlay.remove(); }
			var overlay = document.createElement('div');
			overlay.id = 'calendar-print-overlay';
			// clone only the print root
			var printRoot = document.getElementById('calendar-print-root');
			if (printRoot) {
				overlay.appendChild(printRoot.cloneNode(true));
				document.body.appendChild(overlay);
			}
			// Slight delay to allow overlay injection before print dialog
			setTimeout(function() { window.print(); }, 60);
		} catch (e) {
			window.print();
		}
	}

	function loadCalendarEvents(start, end, callback_function) {
		try {
			// Convert moments to date strings (FullCalendar v3 passes moment objects)
			const startdate = start.format("YYYY-MM-DD");
			const enddate = end.format("YYYY-MM-DD");
			
			frappe.call({
				method: 'connectiam.api.calendar_api.get_all_calendar_events',
				args: {
					startdate: startdate,
					enddate: enddate,
					filters: calendarTypes.join('-')
				},
				callback: function(response) {
					if (response.message && Array.isArray(response.message)) {
						// Process events to ensure proper date formatting for FullCalendar v3
						const processedEvents = response.message.map(event => {
							try {
								// Create a copy of the event to avoid modifying the original
								const processedEvent = Object.assign({}, event);
								
								// Convert ISO strings to moment objects if needed
								if (typeof processedEvent.start === 'string') {
									if ($.fullCalendar && $.fullCalendar.moment) {
										processedEvent.start = $.fullCalendar.moment(processedEvent.start);
										if (!processedEvent.start.isValid()) {
											console.warn('Invalid start date for event:', event);
											return null; // Skip invalid events
										}
									} else {
										console.warn('FullCalendar moment not available, keeping string format for start date');
									}
								}
								if (typeof processedEvent.end === 'string' && processedEvent.end) {
									if ($.fullCalendar && $.fullCalendar.moment) {
										processedEvent.end = $.fullCalendar.moment(processedEvent.end);
										if (!processedEvent.end.isValid()) {
											console.warn('Invalid end date for event:', event);
											processedEvent.end = null; // Clear invalid end date
										}
									} else {
										console.warn('FullCalendar moment not available, keeping string format for end date');
									}
								}
								
								// Fix end date for all-day events (similar to Frappe's implementation)
								if (processedEvent.allDay && processedEvent.end) {
									processedEvent.end = processedEvent.end.add(1, "day").stripTime();
								}
								
								// Ensure title is properly set
								if (!processedEvent.title) {
									if (processedEvent.activity_title) {
										processedEvent.title = processedEvent.activity_title;
									} else if (processedEvent.name) {
										processedEvent.title = processedEvent.name;
									} else {
										processedEvent.title = 'Untitled Event';
									}
								}
								
								// Ensure required properties exist
								if (!processedEvent.id) {
									processedEvent.id = processedEvent.name || Math.random().toString(36).substr(2, 9);
								}
								
								return processedEvent;
							} catch (eventError) {
								console.error('Error processing event:', event, eventError);
								return null; // Skip events that can't be processed
							}
						}).filter(event => event !== null); // Remove null events
						
                        callback_function(processedEvents);
					} else {
						callback_function([]);
					}
				},
				error: function(error) {
					console.error("Error fetching calendar events:", error);
					callback_function([]);
				}
			});

		} catch (error) {
			console.error("Error in loadCalendarEvents:", error);
			callback_function([]);
		}
	}

	function fixCalendarBugUndefineds(page) {
		var wrapper = page.main.find('#calendar-view-cal');
		
		// More comprehensive selector list for calendar title and content
		var titleSelectors = [
			'.fc-left h2',
			'.fc-center h2', 
			'.fc-right h2',
			'.fc-toolbar .fc-left h2',
			'.fc-toolbar .fc-center h2',
			'.fc-toolbar .fc-right h2',
			'.fc-header .fc-left h2',
			'.fc-header .fc-center h2', 
			'.fc-header .fc-right h2',
			'h2',
			'.fc-day-header',
			'.fc-widget-header',
			'.fc-day-number',
			'.fc-day-top'
		];
		
		titleSelectors.forEach(function(selector) {
			var elements = wrapper.find(selector);
			if (elements.length > 0) {
				elements.each(function() {
					var $this = $(this);
					var text = $this.text();
					var html = $this.html();
					
					if (text && text.includes('undefined')) {
						var newText = text.replace(/undefined/g, '');
						var newHtml = html.replace(/undefined/g, '');
						$this.text(newText);
						if (html !== text) {
							$this.html(newHtml);
						}
					}
				});
			}
		});
		
		// Force refresh of day numbers if they appear empty or undefined
		var dayNumbers = wrapper.find('.fc-day-number');
		dayNumbers.each(function() {
			var $dayEl = $(this);
			var text = $dayEl.text();
			if (!text || text === 'undefined' || text.trim() === '') {
				// Try to get the date from data attributes
				var $dayCell = $dayEl.closest('.fc-day');
				if ($dayCell.length > 0) {
					var dateAttr = $dayCell.attr('data-date');
					if (dateAttr) {
						var date = new Date(dateAttr);
						if (!isNaN(date.getTime())) {
							$dayEl.text(date.getDate());
						}
					}
				}
			}
		});
	}

	function fixEventBugUndefineds(page) {
		var wrapper = page.main.find('#calendar-view-cal');
		
		// Comprehensive list of selectors that might contain undefined
		var eventSelectors = [
			'.fc-time',
			'.fc-title', 
			'.fc-event-title',
			'.fc-list-item-title',
			'.fc-list-item-time',
			'.fc-event',
			'.fc-day-number'
		];
		
		eventSelectors.forEach(function(selector) {
			wrapper.find(selector).each(function() {
				var $this = $(this);
				var text = $this.text();
				var html = $this.html();
				
				if (text && text.includes('undefined')) {
					var newText = text.replace(/undefined/g, '');
					var newHtml = html.replace(/undefined/g, '');
					$this.text(newText);
					if (html !== text) {
						$this.html(newHtml);
					}
				}
			});
		});
	}

	function renderCalendarLegend(page) {
		let activities_label = __("Activities");
		let events_label = __("Events");
		let surveys_label = __("Scheduled Surveys");
		let other_label = __("Other");

		const legend_html = `
		<div class="row">
			<div class="col-sm-12">
				<div class="filter-legend">
					<h6 style="margin-bottom: 0px;">Filters:</h6>
					<div class="filter-items" style="display: flex; gap: 20px; flex-wrap: wrap;">
						<label class="filter-item" style="display: flex; align-items: center; cursor: pointer;">
							<input type="checkbox" class="activitiescheck" checked style="margin-right: 8px;">
							<span class="filter-badge" style="background-color: purple; color: white; padding: 4px 8px; border-radius: 4px; font-size: 12px;">
								${activities_label}
							</span>
						</label>
						<label class="filter-item" style="display: flex; align-items: center; cursor: pointer;">
							<input type="checkbox" class="eventscheck" checked style="margin-right: 8px;">
							<span class="filter-badge" style="background-color: #4CAF50; color: white; padding: 4px 8px; border-radius: 4px; font-size: 12px;">
								${events_label}
							</span>
						</label>
						<label class="filter-item" style="display: flex; align-items: center; cursor: pointer;">
							<input type="checkbox" class="surveyscheck" checked style="margin-right: 8px;">
							<span class="filter-badge" style="background-color: blue; color: white; padding: 4px 8px; border-radius: 4px; font-size: 12px;">
								${surveys_label}
							</span>
						</label>
						<label class="filter-item" style="display: flex; align-items: center; cursor: pointer;">
							<input type="checkbox" class="othercheck" checked style="margin-right: 8px;">
							<span class="filter-badge" style="background-color: gray; color: white; padding: 4px 8px; border-radius: 4px; font-size: 12px;">
								${other_label}
							</span>
						</label>
					</div>
				</div>
			</div>
		</div>`;

		page.main.find('#calendar-legend').html(legend_html);

		// Event handlers for filter checkboxes
		page.main.on('change', '.activitiescheck', function () {
			if (this.checked) {
				if (!calendarTypes.includes("activities")) {
					calendarTypes.push("activities");
				}
			} else {
				calendarTypes = calendarTypes.filter(filterItem => filterItem !== "activities");
			}
			if (calendar) {
				calendar.fullCalendar('refetchEvents');
			} else {
				console.warn('Calendar not initialized yet');
			}
		});

		page.main.on('change', '.eventscheck', function () {
			if (this.checked) {
				if (!calendarTypes.includes("events")) {
					calendarTypes.push("events");
				}
			} else {
				calendarTypes = calendarTypes.filter(filterItem => filterItem !== "events");
			}
			if (calendar) {
				calendar.fullCalendar('refetchEvents');
			} else {
				console.warn('Calendar not initialized yet');
			}
		});

		page.main.on('change', '.surveyscheck', function () {
			if (this.checked) {
				if (!calendarTypes.includes("surveys")) {
					calendarTypes.push("surveys");
				}
			} else {
				calendarTypes = calendarTypes.filter(filterItem => filterItem !== "surveys");
			}
		
			if (calendar) {
				calendar.fullCalendar('refetchEvents');
			} else {
				console.warn('Calendar not initialized yet');
			}
		});

		page.main.on('change', '.othercheck', function () {
			if (this.checked) {
				if (!calendarTypes.includes("other")) {
					calendarTypes.push("other");
				}
			} else {
				calendarTypes = calendarTypes.filter(filterItem => filterItem !== "other");
			}
			
			if (calendar) {
				calendar.fullCalendar('refetchEvents');
			} else {
				console.warn('Calendar not initialized yet');
			}
		});
	}
	
	function showCreateDocumentDialog(date) {
		// Format the date for display
		const formattedDate = date.format('YYYY-MM-DD');
		const displayDate = date.format('dddd, MMMM Do YYYY');
		
		// Create dialog with options
		const dialog = new frappe.ui.Dialog({
			title: __('Create New Document'),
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
					fieldname: 'options',
					options: `
						<div style="display: flex; gap: 15px; justify-content: center; flex-wrap: wrap;">
							<button class="btn btn-primary create-activity-btn" style="min-width: 150px; padding: 10px;">
								<i class="fa fa-calendar-plus-o"></i>
								${__('Create Activity')}
							</button>
							<button class="btn btn-success create-event-btn" style="min-width: 150px; padding: 10px;">
								<i class="fa fa-calendar"></i>
								${__('Create Event')}
							</button>
							<button class="btn btn-info create-survey-btn" style="min-width: 150px; padding: 10px;">
								<i class="fa fa-clipboard"></i>
								${__('Schedule Survey')}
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
		
		// Add click handlers for the buttons
		dialog.$wrapper.on('click', '.create-activity-btn', function() {
			dialog.hide();
			createNewActivity(formattedDate);
		});
		
		dialog.$wrapper.on('click', '.create-event-btn', function() {
			dialog.hide();
			createNewEvent(formattedDate);
		});
		
		dialog.$wrapper.on('click', '.create-survey-btn', function() {
			dialog.hide();
			createNewSurvey(formattedDate);
		});
		
		dialog.show();
	}
	
	function createNewActivity(date) {
		// Create moment objects for start and end times
		const startMoment = moment(date + ' 09:00:00');
		const endMoment = moment(date + ' 10:00:00');
		
		// Apply timezone offset like Frappe's calendar does
		startMoment._offset = moment(startMoment).tz(frappe.sys_defaults.time_zone)._offset;
		endMoment._offset = moment(endMoment).tz(frappe.sys_defaults.time_zone)._offset;
		
		// Convert to system datetime format that Frappe expects
		const systemStartDateTime = frappe.datetime.convert_to_system_tz(startMoment.locale("en"));
		const systemEndDateTime = frappe.datetime.convert_to_system_tz(endMoment.locale("en"));
		
		// Navigate to new Activity form with the selected date
		frappe.new_doc('Activity', {
			activity_start: systemStartDateTime,
			activity_end: systemEndDateTime
		});
	}
	
	function createNewEvent(date) {
		// Create moment objects for start and end times
		const startMoment = moment(date + ' 09:00:00');
		const endMoment = moment(date + ' 10:00:00');
		
		// Apply timezone offset like Frappe's calendar does
		startMoment._offset = moment(startMoment).tz(frappe.sys_defaults.time_zone)._offset;
		endMoment._offset = moment(endMoment).tz(frappe.sys_defaults.time_zone)._offset;
		
		// Convert to system datetime format that Frappe expects
		const systemStartDateTime = frappe.datetime.convert_to_system_tz(startMoment.locale("en"));
		const systemEndDateTime = frappe.datetime.convert_to_system_tz(endMoment.locale("en"));
		
		// Navigate to new Calendar Event form with the selected date
		frappe.new_doc('Calendar Event', {
			starts_on: systemStartDateTime,
			ends_on: systemEndDateTime
		});
	}
	
			function createNewSurvey(date) {
			// Navigate to new Survey Scheduling form with the selected date
			frappe.new_doc('Survey Scheduling', {
				start_date: date
			});
		}
	
	function updateEventDate(event, delta, revertFunc) {
		// Show confirmation dialog with the actual new date
		const newDate = event.start.format('dddd, MMMM Do YYYY');
		
		frappe.confirm(
			__('Update event date?') + '<br><br>' + 
			__('Move "{0}" to {1}?', [event.title, newDate]),
			function() {
				// User confirmed - update the document
				if (event.activity_id) {
					updateActivityDate(event, delta, revertFunc);
				} else if (event.event_id) {
					updateEventDocumentDate(event, delta, revertFunc);
									} else if (event.survey_scheduling_id) {
						updateSurveySchedulingDate(event, delta, revertFunc);
					} else {
					frappe.show_alert({
						message: __('Unable to determine document type'),
						indicator: 'red'
					});
					revertFunc();
				}
			},
			function() {
				// User cancelled - revert the change
				revertFunc();
			}
		);
	}
	
	function updateEventDuration(event, delta, revertFunc) {
		// Show confirmation dialog
		frappe.confirm(
			__('Update event duration?') + '<br><br>' + 
			__('Change duration of "{0}"?', [event.title]),
			function() {
				// User confirmed - update the document
				if (event.activity_id) {
					updateActivityDuration(event, delta, revertFunc);
				} else if (event.event_id) {
					updateEventDocumentDuration(event, delta, revertFunc);
				} else if (event.survey_scheduling_id) {
					// Scheduled surveys don't have duration, so just show a message
					frappe.show_alert({
						message: __('Scheduled surveys do not have duration'),
						indicator: 'yellow'
					});
					revertFunc();
				} else {
					frappe.show_alert({
						message: __('Unable to determine document type'),
						indicator: 'red'
					});
					revertFunc();
				}
			},
			function() {
				// User cancelled - revert the change
				revertFunc();
			}
		);
	}
	
	function updateActivityDate(event, delta, revertFunc) {
		// Use the event's current start/end dates directly after the move
		// instead of calculating with delta to avoid timezone issues
		const newStart = event.start.clone();
		const newEnd = event.end ? event.end.clone() : null;
		
		frappe.call({
			method: 'frappe.client.set_value',
			args: {
				doctype: 'Activity',
				name: event.activity_id,
				fieldname: {
					activity_start: newStart.format('YYYY-MM-DD HH:mm:ss'),
					activity_end: newEnd ? newEnd.format('YYYY-MM-DD HH:mm:ss') : null
				}
			},
			callback: function(response) {
				if (response.exc) {
					frappe.show_alert({
						message: __('Error updating activity: {0}', [response.exc]),
						indicator: 'red'
					});
					revertFunc();
				} else {
					frappe.show_alert({
						message: __('Activity updated successfully'),
						indicator: 'green'
					});
				}
			},
			error: function(error) {
				console.error('Error updating activity:', error);
				frappe.show_alert({
					message: __('Error updating activity'),
					indicator: 'red'
				});
				revertFunc();
			}
		});
	}
	
	function updateEventDocumentDate(event, delta, revertFunc) {
		// Use the event's current start/end dates directly after the move
		// instead of calculating with delta to avoid timezone issues
		const newStart = event.start.clone();
		const newEnd = event.end ? event.end.clone() : null;
		
		frappe.call({
			method: 'frappe.client.set_value',
			args: {
				doctype: 'Calendar Event',
				name: event.event_id,
				fieldname: {
					starts_on: newStart.format('YYYY-MM-DD HH:mm:ss'),
					ends_on: newEnd ? newEnd.format('YYYY-MM-DD HH:mm:ss') : null
				}
			},
			callback: function(response) {
				if (response.exc) {
					frappe.show_alert({
						message: __('Error updating event: {0}', [response.exc]),
						indicator: 'red'
					});
					revertFunc();
				} else {
					frappe.show_alert({
						message: __('Event updated successfully'),
						indicator: 'green'
					});
				}
			},
			error: function(error) {
				console.error('Error updating event:', error);
				frappe.show_alert({
					message: __('Error updating event'),
					indicator: 'red'
				});
				revertFunc();
			}
		});
	}
	
	function updateActivityDuration(event, delta, revertFunc) {
		// Only update end date for resize
		const newEnd = event.end ? event.end.clone().add(delta) : null;
		
		frappe.call({
			method: 'frappe.client.set_value',
			args: {
				doctype: 'Activity',
				name: event.activity_id,
				fieldname: {
					activity_end: newEnd ? newEnd.format('YYYY-MM-DD HH:mm:ss') : null
				}
			},
			callback: function(response) {
				if (response.exc) {
					frappe.show_alert({
						message: __('Error updating activity duration: {0}', [response.exc]),
						indicator: 'red'
					});
					revertFunc();
				} else {
					frappe.show_alert({
						message: __('Activity duration updated successfully'),
						indicator: 'green'
					});
					// Update the event object with new end date
					event.end = newEnd;
				}
			},
			error: function(error) {
				console.error('Error updating activity duration:', error);
				frappe.show_alert({
					message: __('Error updating activity duration'),
					indicator: 'red'
				});
				revertFunc();
			}
		});
	}
	
	function updateEventDocumentDuration(event, delta, revertFunc) {
		// Only update end date for resize
		const newEnd = event.end ? event.end.clone().add(delta) : null;
		
		frappe.call({
			method: 'frappe.client.set_value',
			args: {
				doctype: 'Calendar Event',
				name: event.event_id,
				fieldname: {
					ends_on: newEnd ? newEnd.format('YYYY-MM-DD HH:mm:ss') : null
				}
			},
			callback: function(response) {
				if (response.exc) {
					frappe.show_alert({
						message: __('Error updating event duration: {0}', [response.exc]),
						indicator: 'red'
					});
					revertFunc();
				} else {
					frappe.show_alert({
						message: __('Event duration updated successfully'),
						indicator: 'green'
					});
					// Update the event object with new end date
					event.end = newEnd;
				}
			},
			error: function(error) {
				console.error('Error updating event duration:', error);
				frappe.show_alert({
					message: __('Error updating event duration'),
					indicator: 'red'
				});
				revertFunc();
			}
		});
	}
	
	function updateSurveySchedulingDate(event, delta, revertFunc) {
		// Use the event's current start date directly after the move
		const newStart = event.start.clone();
		
		frappe.call({
			method: 'frappe.client.set_value',
			args: {
				doctype: 'Survey Scheduling',
				name: event.survey_scheduling_id,
				fieldname: {
					start_date: newStart.format('YYYY-MM-DD')
				}
			},
			callback: function(response) {
				if (response.exc) {
					frappe.show_alert({
						message: __('Error updating scheduled survey: {0}', [response.exc]),
						indicator: 'red'
					});
					revertFunc();
				} else {
					frappe.show_alert({
						message: __('Scheduled survey updated successfully'),
						indicator: 'green'
					});
				}
			},
			error: function(error) {
				console.error('Error updating scheduled survey:', error);
				frappe.show_alert({
					message: __('Error updating scheduled survey'),
					indicator: 'red'
				});
				revertFunc();
			}
		});
	}
}; 