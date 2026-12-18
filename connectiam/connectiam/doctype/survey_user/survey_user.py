# Copyright (c) 2024, QualitasSocialTech and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document
from frappe import _


class Survey_User(Document):
	def before_insert(self):
		# Try to auto-fill from form_dict if fields are empty
		if not self.user_doctype and not self.user_document:
			form_dict = frappe.local.form_dict
			if form_dict.get("beneficiary"):
				self.user_doctype = "Beneficiary"
				self.user_document = form_dict.get("beneficiary")
				self.beneficiary = form_dict.get("beneficiary")
		
		if not self.workspace:
			# Get the logged in user
			logged_user = frappe.session.user
			
			# Look up the workspace for this user
			workspace_member = frappe.get_all(
				"Connectiam Workspace Member",
				filters={"user": logged_user},
				fields=["workspace"]
			)
			
			# Check if user belongs to a workspace
			if not workspace_member:
				frappe.throw(_("You don't belong to any workspace. Cannot create this document."))
			
			# Set the workspace field
			self.workspace = workspace_member[0].workspace
		
		# If user_doctype is "Beneficiary", set the beneficiary field to user_document
		if self.user_doctype == "Beneficiary":
			self.beneficiary = self.user_document

	def validate(self):
		self.ensure_question_text_loaded()
		# If survey is complete, compute the total value
		if self.is_survey_complete():
			self.compute_total_value()

	
	def ensure_question_text_loaded(self):
		"""Make sure all question texts are loaded from the linked survey"""
		if self.survey:
			survey = frappe.get_doc("Survey", self.survey)
			for i in range(1, 21):
				question_field = f"question{i}"
				question_text_field = f"question{i}_text"
				
				# Check if the survey has this question field defined
				if hasattr(survey, question_field) and getattr(survey, question_field):
					question_ref = getattr(survey, question_field)
					
					# If the question reference exists, try to fetch the actual question text
					question_text = None
					if frappe.db.exists("Survey Question", question_ref):
						question_text = frappe.db.get_value("Survey Question", question_ref, "question_text")
					elif frappe.db.exists("Survey_Question", question_ref):
						question_text = frappe.db.get_value("Survey_Question", question_ref, "question_text")
					
					if question_text:
						setattr(self, question_text_field, question_text)
					# If not a Survey Question reference, use the value directly (backward compatibility)
					else:
						setattr(self, question_text_field, question_ref)
	
	def get_answered_questions_count(self):
		"""Return the number of questions that have been answered"""
		count = 0
		for i in range(1, 21):
			if getattr(self, f"question{i}"):
				count += 1
		return count
	
	def get_total_questions_count(self):
		"""Return the total number of questions in this survey"""
		count = 0
		for i in range(1, 21):
			if getattr(self, f"question{i}_text"):
				count += 1
		return count
	
	def is_survey_complete(self):
		"""Check if all questions have been answered"""
		answered = self.get_answered_questions_count()
		total = self.get_total_questions_count()
		return total > 0 and answered == total

	def compute_total_value(self):
		"""Compute and set total_value by summing selected option values for single-choice questions.
		Default each option value to 0 when missing."""
		if not self.survey:
			return
		try:
			survey_doc = frappe.get_doc("Survey", self.survey)
		except Exception:
			return
		total_value_sum = 0
		for i in range(1, 21):
			question_link = getattr(survey_doc, f"question{i}", None)
			answer_text = getattr(self, f"question{i}", None)
			if not question_link or not answer_text:
				continue
			# Load question doc and find which option matched the stored answer text
			try:
				question_doc = frappe.get_doc("Survey Question", question_link)
			except Exception:
				continue
			if getattr(question_doc, "question_type", None) != "Single Choice":
				continue
			matched_value = 0
			for opt_idx in range(1, 5):
				opt_text = getattr(question_doc, f"option{opt_idx}_text", None)
				if opt_text and opt_text == answer_text:
					matched_value = getattr(question_doc, f"option{opt_idx}_value", 0) or 0
					break
			total_value_sum += int(matched_value or 0)
		# Set and persist total_value
		try:
			self.db_set("total_value", int(total_value_sum), update_modified=False)
		except Exception:
			# Fallback to setting on doc; will save with normal flow
			setattr(self, "total_value", int(total_value_sum))


@frappe.whitelist()
def get_survey_question_texts(survey_user: str | None = None, survey: str | None = None):
	"""Return question metadata and totals for a Survey_User's linked Survey.

	Args:
		survey_user: Optional Survey_User name. If provided, used to infer survey and answers.
		survey: Optional Survey name. Used if survey_user is not provided or missing survey link.

	Returns:
		Dict with keys:
		- questions: mapping of index ("1".."20") to {id: question_docname, text: question_text}
		- survey_title: human-readable title or the survey name
		- total_value: computed total value based on answers if survey_user provided; otherwise None
	"""
	result = {
		"questions": {},
		"survey_title": None,
		"total_value": None,
	}

	survey_user_doc = None
	if survey_user:
		try:
			survey_user_doc = frappe.get_doc("Survey_User", survey_user)
		except Exception:
			# Ignore missing/new
			pass

	survey_name = survey or (getattr(survey_user_doc, "survey", None) if survey_user_doc else None)
	if not survey_name:
		return result

	try:
		survey_doc = frappe.get_doc("Survey", survey_name)
	except Exception:
		return result

	# Pick a reasonable title
	survey_title = getattr(survey_doc, "title", None) or getattr(survey_doc, "survey_name", None) or getattr(survey_doc, "name", None)
	result["survey_title"] = survey_title

	# Build questions map
	for i in range(1, 21):
		qfield = f"question{i}"
		qname = getattr(survey_doc, qfield, None)
		if not qname:
			continue
		qtext = None
		# Prefer canonical doctype name
		try:
			if frappe.db.exists("Survey Question", qname):
				qtext = frappe.db.get_value("Survey Question", qname, "question_text")
			elif frappe.db.exists("Survey_Question", qname):
				qtext = frappe.db.get_value("Survey_Question", qname, "question_text")
		except Exception:
			qtext = None
		result["questions"][str(i)] = {"id": qname, "text": qtext or ""}

	# Compute total value based on current answers if we have the Survey_User doc
	if survey_user_doc:
		total_value_sum = 0
		for i in range(1, 21):
			qname = getattr(survey_doc, f"question{i}", None)
			answer_text = getattr(survey_user_doc, f"question{i}", None)
			if not qname or not answer_text:
				continue
			try:
				qdoc = frappe.get_doc("Survey Question", qname)
			except Exception:
				continue
			if getattr(qdoc, "question_type", None) != "Single Choice":
				continue
			matched_value = 0
			for opt_idx in range(1, 5):
				opt_text = getattr(qdoc, f"option{opt_idx}_text", None)
				if opt_text and opt_text == answer_text:
					matched_value = getattr(qdoc, f"option{opt_idx}_value", 0) or 0
					break
			total_value_sum += int(matched_value or 0)
		result["total_value"] = int(total_value_sum)

	return result
