// Copyright (c) 2024, QualitasSocialTech and contributors
// For license information, please see license.txt

frappe.ui.form.on("Survey Question", {
	refresh(frm) {
		frm.trigger('render_single_choice_explanation');
	},

	question_type(frm) {
		frm.trigger('render_single_choice_explanation');
	},

	render_single_choice_explanation(frm) {
		if (frm.doc.question_type === 'Single Choice') {
			const html = `
				<div style="margin-top: 6px; color: #6b7280;">
					${__("For Single Choice questions, you may optionally assign an integer value to each option (defaults to 0). When a survey is completed, the total score is computed by summing the values of the selected options across all Single Choice questions. Negative values are accepted.")}
				</div>
			`;
			if (frm.fields_dict.single_choice_explanation_html) {
				$(frm.fields_dict.single_choice_explanation_html.wrapper).html(html);
			}
		} else {
			if (frm.fields_dict.single_choice_explanation_html) {
				$(frm.fields_dict.single_choice_explanation_html.wrapper).empty();
			}
		}
	}
});
