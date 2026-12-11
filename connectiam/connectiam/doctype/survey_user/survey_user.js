// Copyright (c) 2024, QualitasSocialTech and contributors
// For license information, please see license.txt

frappe.ui.form.on("Survey_User", {
	onload(frm) {
		// Auto-fill fields when creating new document from dashboard
		if (frm.is_new()) {
			console.log('Survey_User onload - is new document');
			console.log('frappe.route_options:', frappe.route_options);
			console.log('Current doc:', frm.doc);
			frm.trigger('auto_fill_from_route');
		}
	},
	
	refresh(frm) {
		// Auto-fill fields when creating new document from dashboard
		if (frm.is_new()) {
			console.log('Survey_User refresh - is new document');
			frm.trigger('auto_fill_from_route');
		}
		// Refresh all HTML fields to show the latest data
		frm.trigger('update_html_fields');
	},
	
	after_save(frm) {
		// Update HTML fields after saving to reflect any changes
		frm.trigger('update_html_fields');
	},
	
	// Update HTML fields whenever any of the question or answer fields change
	question1: function(frm) { frm.trigger('update_html_fields'); },
	question2: function(frm) { frm.trigger('update_html_fields'); },
	question3: function(frm) { frm.trigger('update_html_fields'); },
	question4: function(frm) { frm.trigger('update_html_fields'); },
	question5: function(frm) { frm.trigger('update_html_fields'); },
	question6: function(frm) { frm.trigger('update_html_fields'); },
	question7: function(frm) { frm.trigger('update_html_fields'); },
	question8: function(frm) { frm.trigger('update_html_fields'); },
	question9: function(frm) { frm.trigger('update_html_fields'); },
	question10: function(frm) { frm.trigger('update_html_fields'); },
	question11: function(frm) { frm.trigger('update_html_fields'); },
	question12: function(frm) { frm.trigger('update_html_fields'); },
	question13: function(frm) { frm.trigger('update_html_fields'); },
	question14: function(frm) { frm.trigger('update_html_fields'); },
	question15: function(frm) { frm.trigger('update_html_fields'); },
	question16: function(frm) { frm.trigger('update_html_fields'); },
	question17: function(frm) { frm.trigger('update_html_fields'); },
	question18: function(frm) { frm.trigger('update_html_fields'); },
	question19: function(frm) { frm.trigger('update_html_fields'); },
	question20: function(frm) { frm.trigger('update_html_fields'); },
	
	question1_text: function(frm) { frm.trigger('update_html_fields'); },
	question2_text: function(frm) { frm.trigger('update_html_fields'); },
	question3_text: function(frm) { frm.trigger('update_html_fields'); },
	question4_text: function(frm) { frm.trigger('update_html_fields'); },
	question5_text: function(frm) { frm.trigger('update_html_fields'); },
	question6_text: function(frm) { frm.trigger('update_html_fields'); },
	question7_text: function(frm) { frm.trigger('update_html_fields'); },
	question8_text: function(frm) { frm.trigger('update_html_fields'); },
	question9_text: function(frm) { frm.trigger('update_html_fields'); },
	question10_text: function(frm) { frm.trigger('update_html_fields'); },
	question11_text: function(frm) { frm.trigger('update_html_fields'); },
	question12_text: function(frm) { frm.trigger('update_html_fields'); },
	question13_text: function(frm) { frm.trigger('update_html_fields'); },
	question14_text: function(frm) { frm.trigger('update_html_fields'); },
	question15_text: function(frm) { frm.trigger('update_html_fields'); },
	question16_text: function(frm) { frm.trigger('update_html_fields'); },
	question17_text: function(frm) { frm.trigger('update_html_fields'); },
	question18_text: function(frm) { frm.trigger('update_html_fields'); },
	question19_text: function(frm) { frm.trigger('update_html_fields'); },
	question20_text: function(frm) { frm.trigger('update_html_fields'); },
	
	user_doctype: function(frm) {
		// Clear user_document when user_doctype changes
		if (frm.doc.user_doctype !== 'Beneficiary') {
			frm.set_value('beneficiary', '');
		}
	},
	
	user_document: function(frm) {
		// If user_doctype is Beneficiary, set the beneficiary field
		if (frm.doc.user_doctype === 'Beneficiary' && frm.doc.user_document) {
			frm.set_value('beneficiary', frm.doc.user_document);
		}
	},
	
	auto_fill_from_route: function(frm) {
		console.log('=== Auto-fill function called ===');
		let beneficiary_id = null;
		
		// Method 0: Check if beneficiary field is already set (most reliable)
		if (frm.doc.beneficiary) {
			beneficiary_id = frm.doc.beneficiary;
			console.log('Found beneficiary already set in doc:', beneficiary_id);
		}
		
		// Method 1: Check frappe.route_options (most reliable for dashboard links)
		if (!beneficiary_id) {
			console.log('Checking frappe.route_options:', frappe.route_options);
			if (frappe.route_options) {
				if (frappe.route_options.beneficiary) {
					beneficiary_id = frappe.route_options.beneficiary;
					console.log('Found beneficiary in route_options.beneficiary:', beneficiary_id);
				}
				if (frappe.route_options.user_document) {
					beneficiary_id = frappe.route_options.user_document;
					console.log('Found beneficiary in route_options.user_document:', beneficiary_id);
				}
			}
		}
		
		// Method 2: Check URL parameters
		if (!beneficiary_id) {
			const urlParams = new URLSearchParams(window.location.search);
			console.log('URL params:', urlParams.toString());
			if (urlParams.get('beneficiary')) {
				beneficiary_id = urlParams.get('beneficiary');
				console.log('Found beneficiary in URL params:', beneficiary_id);
			}
		}
		
		// Method 3: Check document referrer for beneficiary context
		if (!beneficiary_id && document.referrer) {
			console.log('Document referrer:', document.referrer);
			try {
				const referrer = new URL(document.referrer);
				const referrerHash = referrer.hash.substring(1); // Remove # from start
				console.log('Referrer hash:', referrerHash);
				if (referrerHash.includes('Form/Beneficiary/')) {
					const matches = referrerHash.match(/Form\/Beneficiary\/([^\/\?]+)/);
					if (matches && matches[1]) {
						beneficiary_id = decodeURIComponent(matches[1]);
						console.log('Found beneficiary in referrer:', beneficiary_id);
					}
				}
			} catch (e) {
				console.log('Error parsing referrer:', e);
			}
		}
		
		// Apply the auto-fill
		if (beneficiary_id) {
			console.log('Auto-filling Survey_User with beneficiary:', beneficiary_id);
			if (!frm.doc.user_doctype) {
				frm.set_value('user_doctype', 'Beneficiary');
			}
			if (!frm.doc.user_document) {
				frm.set_value('user_document', beneficiary_id);
			}
			if (!frm.doc.beneficiary) {
				frm.set_value('beneficiary', beneficiary_id);
			}
		} else {
			console.log('No beneficiary context found');
		}
		
		// Also check for pre-set values in route_options
		if (frappe.route_options && frappe.route_options.user_doctype && !frm.doc.user_doctype) {
			console.log('Setting user_doctype from route_options:', frappe.route_options.user_doctype);
			frm.set_value('user_doctype', frappe.route_options.user_doctype);
		}
		
		// Clear route_options after using them
		if (frappe.route_options) {
			console.log('Clearing route_options');
			frappe.route_options = null;
		}
		
		console.log('=== Auto-fill function completed ===');
	},
	
	update_html_fields: function(frm) {
		// Update survey status
		let answered = 0;
		let total = 0;
		
		// Count questions and answers
		for (let i = 1; i <= 20; i++) {
			if (frm.doc[`question${i}_text`]) {
				total++;
				if (frm.doc[`question${i}`]) {
					answered++;
				}
			}
		}
		
		let percent = total === 0 ? 0 : Math.round((answered / total) * 100);
		let baseStatusHtml = `<div style="padding: 20px 0 40px 10px;"><strong style="font-size: 1.5em;">${__('Completion Status')}</strong>: <span style=\"font-size: 1.2em; padding: 10px 0 10px 10px;\">${answered} / ${total} ${__('questions answered')} (${percent}%)</span></div>`;
		$(frm.fields_dict.survey_status_html.wrapper).html(baseStatusHtml);

		// Fetch question texts and survey info from backend
		frappe.call({
			method: 'connectiam.connectiam.doctype.survey_user.survey_user.get_survey_question_texts',
			args: {
				survey_user: frm.doc.name || null,
				survey: frm.doc.survey || null
			}
		}).then(r => {
			const data = (r && r.message) ? r.message : {};
			const questions = data.questions || {};
			// Rebuild status with survey title and total value if available
			let extraBits = '';
			if (data.survey_title) {
				extraBits += `<span style="margin-left: 15px;">${__('Survey')}: <strong>${frappe.utils.escape_html(String(data.survey_title))}</strong></span>`;
			}
			if (typeof data.total_value === 'number') {
				extraBits += `<span style="margin-left: 15px;">${__('Total Value')}: <strong>${data.total_value}</strong></span>`;
			} else if (typeof frm.doc.total_value === 'number') {
				extraBits += `<span style="margin-left: 15px;">${__('Total Value')}: <strong>${frm.doc.total_value}</strong></span>`;
			}
			let statusHtml = `<div style="padding: 20px 0 40px 10px;"><strong style="font-size: 1.5em;">${__('Completion Status')}</strong>: <span style=\"font-size: 1.2em; padding: 10px 0 10px 10px;\">${answered} / ${total} ${__('questions answered')} (${percent}%)</span>${extraBits}</div>`;
			$(frm.fields_dict.survey_status_html.wrapper).html(statusHtml);

			// Update each question field using backend texts
			for (let i = 1; i <= 20; i++) {
				let html = '';
				const q = questions[String(i)];
				if (q && q.text) {
					const questionText = q.text || '';
					html = `<div style="margin-bottom: 15px">
						<div style="font-weight: bold;">${frappe.utils.escape_html(questionText)}</div>
						<div style="margin-left: 15px; margin-top: 5px;">
							${frm.doc[`question${i}`] ? 
								frappe.utils.escape_html(frm.doc[`question${i}`]) : 
								'<span style="color: #d45b5b; font-style: italic;">' + __('Not answered') + '</span>'}
						</div>
					</div>`;
				}
				$(frm.fields_dict[`question${i}_html`].wrapper).html(html);
				// Hide when there is no question text
				frm.set_df_property(`question${i}_html`, 'hidden', html ? 0 : 1);
			}
		});
	}
});
