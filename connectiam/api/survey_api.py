import frappe
import json
from datetime import timedelta
from frappe.utils import getdate, get_datetime
from frappe import request
from frappe import _


 
@frappe.whitelist(methods=["GET"])
def get_assigned_surveys_for_beneficiary():
    """Get all surveys assigned to a beneficiary.
    
    Returns:
        list: List of assigned survey dictionaries containing survey details
    """
    beneficiary_id = frappe.request.args.get('beneficiary_id')
    if not beneficiary_id:
        frappe.throw("beneficiary_id parameter is required")

    # Get all User_Survey records for this beneficiary
    assigned_surveys = frappe.get_list('Survey_User',
        filters={
            'user_document': beneficiary_id,
            'user_doctype': 'Beneficiary'
        },
        fields=['*']
    )

    # Get full survey details for each assigned survey
    surveys = []
    for assigned_survey in assigned_surveys:
        # Get activity title if available
        activity_title = assigned_survey.activity
        if assigned_survey.activity and frappe.db.exists("Activity", assigned_survey.activity):
            activity_title = frappe.db.get_value("Activity", assigned_survey.activity, "activity_title")
        
        # Get survey title
        survey_title = assigned_survey.survey
        if assigned_survey.survey and frappe.db.exists("Survey", assigned_survey.survey):
            survey_title = frappe.db.get_value("Survey", assigned_survey.survey, "title")

        # Calculate total and answered questions
        total_questions = 0
        answered_questions = 0
        for i in range(1, 21):
            question_field = f'question{i}'
            if getattr(assigned_survey, question_field + '_text'):
                total_questions += 1
                if getattr(assigned_survey, question_field ):
                    answered_questions += 1

        survey_dict = {
            'name': assigned_survey.name,
            'survey_name': assigned_survey.survey,
            'activity': activity_title,
            'survey': survey_title,
            'total_questions': total_questions,
            'answered_questions': answered_questions,
            'date_assigned': assigned_survey.date_assigned,
            'finished_date': assigned_survey.finished_date,
            'total_value': getattr(assigned_survey, 'total_value', 0) or 0,
        }
        # Dynamically add question text/answer and stats fields 1..20
        for i in range(1, 21):
            survey_dict[f'question{i}_text'] = getattr(assigned_survey, f'question{i}_text')
            survey_dict[f'question{i}'] = getattr(assigned_survey, f'question{i}')
        for i in range(1, 21):
            survey_dict[f'question{i}_times_sent'] = getattr(assigned_survey, f'question{i}_times_sent')
            survey_dict[f'question{i}_last_sent'] = getattr(assigned_survey, f'question{i}_last_sent')
        survey_dict.update({
            'doctype': 'Survey_User'
        })
        surveys.append(survey_dict)

    return surveys

@frappe.whitelist(methods=["GET"])
def get_surveys_for_beneficiaries():
    """Get a list of all survey documents.
    
    Returns:
        list: List of survey dictionaries containing all fields from Survey doctype
    """


    surveys = frappe.get_list('Survey',
        fields=['*']
    )
   
    # Clean surveys to only include essential fields
    cleaned_surveys = []
    for survey in surveys:
        
        # Get question details for each question field
        for i in range(1, 21):
            question_field = f'question{i}'
            question_doc = None
            if survey.get(question_field):
                if frappe.db.exists('Survey Question', survey.get(question_field)):
                    question_doc = frappe.get_doc('Survey Question', survey.get(question_field))

                    survey[question_field] = {
                        'question_type': {'name': question_doc.question_type,
                                          'display_name':_(question_doc.question_type)
                                        },
                        'question_text': question_doc.question_text,
                        'answer_options': [
                            question_doc.option1_text,
                            question_doc.option2_text,
                            question_doc.option3_text,
                            question_doc.option4_text
                        ]
                    }
            else:
                survey[question_field] = None

        cleaned_survey = {
            'name': survey.name,
            'title': survey.title,
            'target': _(survey.target),
            'doctype': 'Survey'
        }
        for i in range(1, 21):
            cleaned_survey[f'question{i}'] = survey.get(f'question{i}')
        cleaned_surveys.append(cleaned_survey)
    
    surveys = cleaned_surveys
    return surveys


# to run this function without waiting for the scheduler defined in hooks.py, run on the terminal:
# bench execute connectiam.api.survey_api.scheduled_assign_surveys
def scheduled_assign_surveys():
    frappe.logger().info("Running scheduled_assign_surveys")
    frappe.enqueue(
        'connectiam.api.survey_api.rqjob_activity_survey_assignation',
        queue='default',
        timeout=300,
        event = 'rqjob_activity_survey_assignation'
    )

def rqjob_activity_survey_assignation():

    workspaces = frappe.get_all('Connectiam Workspace', fields=['*'])

    for workspace in workspaces:
        if workspace.activity_satisfaction_survey:
            # Get all activities
            activities = frappe.get_list('Activity', 
                filters={'workspace': workspace.name},
                fields=['name', 'activity_start', 'activity_end']
            )

            # Get current datetime for comparison
            current_datetime = get_datetime()

            # Filter activities to only include those that ended more than a day ago and less than two days ago
            lower_bound_end = current_datetime - timedelta(days=2)
            upper_bound_end = current_datetime - timedelta(days=1)
            activities = [
                activity for activity in activities
                if (
                    activity.activity_end
                    and activity.activity_end > lower_bound_end
                    and activity.activity_end < upper_bound_end
                )
            ]
    
            # main loop
            for activity in activities:
                # Get all beneficiary_activities for this activity
                beneficiary_activities = frappe.get_all('Beneficiary_Activity',
                    filters={
                        'activity': activity.name,
                        'status': ['in', ['Accepted', 'Joined', 'Prescribed']],
                        'attendance_status': ['in', ['Unknown', 'Attended']]
                    },
                    fields=['name', 'beneficiary']
                )
                
                # For each beneficiary activity
                for beneficiary_activity in beneficiary_activities:
                    if not frappe.db.exists('Beneficiary', beneficiary_activity.beneficiary):
                        continue
                    # Get existing satisfaction survey assignments for this activity/beneficiary
                    existing_survey_assignations = frappe.get_all('Survey_User',
                        filters={
                            'user_doctype': 'Beneficiary',
                            'user_document': beneficiary_activity.beneficiary,
                            'survey': workspace.activity_satisfaction_survey,
                            'activity': activity.name
                        },
                        fields=['*']
                    )

                    if existing_survey_assignations and len(existing_survey_assignations) > 0:
                        continue
                    else:
                        # Create new survey assignment for beneficiary
                        survey_user = frappe.get_doc({
                            "doctype": "Survey_User", 
                            "user_doctype": "Beneficiary",
                            "user_document": beneficiary_activity.beneficiary,
                            "survey": workspace.activity_satisfaction_survey,
                            "activity": activity.name,
                            "date_assigned": get_datetime(),
                        })
                        survey_user.insert()
                        frappe.db.commit()
                        print(f"Created activity survey for {beneficiary_activity.beneficiary}")

def schedule_send_questions_to_raven():
    frappe.logger().info("Running scheduled_send_questions_to_raven")
    lock_key = "send_questions_to_raven_lock"
    if frappe.cache.get_value(lock_key):
        frappe.logger().info("send_questions_to_raven job already running, skipping")
        return
    # Set lock BEFORE enqueuing to close the race window between check and job start
    frappe.cache.set_value(lock_key, True, expires_in_sec=3600)
    frappe.enqueue(
        'connectiam.api.survey_api.rqjob_send_questions_to_raven',
        queue='long',
        timeout=1500,
    )

def send_survey_question_through_raven(question_payload, survey_user_doc=None, question_idx=None):
    """
    Send a survey question through Raven using the interactive poll system
    """
    import json
    from frappe.utils import now, get_datetime

    try:
        # Dedup guard: check DB for an existing poll created in the last 24 hours
        # for this (survey_assignation_id, question_idx). This survives concurrent
        # job execution while still allowing legitimate re-sends in the future.
        survey_assignation_id = question_payload.get("survey_assignation_id")
        if survey_assignation_id and question_idx:
            existing_poll = frappe.db.sql("""
                SELECT name FROM `tabRaven Poll`
                WHERE callback_handler = %s
                AND JSON_UNQUOTE(JSON_EXTRACT(callback_params, '$.survey_assignation_id')) = %s
                AND JSON_UNQUOTE(JSON_EXTRACT(callback_params, '$.question_idx')) = %s
                AND creation >= NOW() - INTERVAL 24 HOUR
                LIMIT 1
            """, (
                "connectiam.api.survey_api.handle_survey_question_response",
                survey_assignation_id,
                str(question_idx)
            ))
            if existing_poll:
                frappe.logger().info(
                    f"Skipping duplicate poll for survey {survey_assignation_id} question {question_idx} "
                    f"(existing poll: {existing_poll[0][0]})"
                )
                return

        # Get the bot user from settings
        bot_user = frappe.db.get_single_value("Connectiam Global Settings", "bot_user")
        if not bot_user:
            frappe.log_error("No bot_user configured in Connectiam Global Settings", "Survey Question Error")
            return
        
        # Get the recipient user
        recipient_user = question_payload["recipient_raven_user"]
        
        # Store current user and language to restore later
        current_user = frappe.session.user
        current_lang = frappe.local.lang
        
        # Get recipient's language preference and set it BEFORE building the message
        recipient_lang = frappe.get_cached_value("User", recipient_user, "language")
        if recipient_lang:
            frappe.local.lang = recipient_lang
        
        # Build the question message in the recipient's language
        question_text = question_payload["question_text"]
        context = question_payload["context"]
        
        # Build the question with context
        if context:
            question_message = f"📋 {_('Survey Question')}\n\n"
            question_message += f"📝 {context}\n\n"
            question_message += f"{question_text}"
        else:
            question_message = f"📋 {_('Survey Question')}\n\n{question_text}"
        
        # Convert answer options to interactive poll format
        poll_options = []
        for option in question_payload["answer_options"]:
            poll_options.append({
                "option": _(option["option"]),
                "option_value": str(option["idx"]),  # Use the option index as value
                "action_type": "callback"
            })
        
        # Import the required Raven functions
        from raven.api.raven_poll import create_interactive_poll
        from raven.api.raven_channel import create_direct_message_channel
        
        # Impersonate the bot user for sending the message
        frappe.set_user(bot_user)
        
        # Create or get DM channel with recipient
        channel_result = create_direct_message_channel(recipient_user)
        
        # Handle channel result (string for existing, object for new)
        if isinstance(channel_result, str):
            channel_id = channel_result
        else:
            channel_id = channel_result.name
        
        # Send interactive poll
        poll_id = create_interactive_poll(
            channel_id=channel_id,
            question=question_message,
            options=poll_options,
            callback_handler="connectiam.api.survey_api.handle_survey_question_response",
            callback_params={
                "survey_assignation_id": question_payload["survey_assignation_id"],
                "question_idx": question_payload["question_idx"],
                "context": context
            }
        )
        
        frappe.log_error(f"Successfully sent survey question poll {poll_id} to user {recipient_user}", "Survey Question Success")
        print(f"Successfully sent survey question poll {poll_id} to user {recipient_user}")
        # Update the times_sent count and timestamp for this question
        if survey_user_doc and question_idx:
            try:
                survey_assignation_id = question_payload.get("survey_assignation_id")
                if survey_assignation_id:
                    question_times_sent_field = f"question{question_idx}_times_sent"
                    question_last_sent_field = f"question{question_idx}_last_sent"

                    current_times_sent = frappe.db.get_value("Survey_User", survey_assignation_id, question_times_sent_field) or 0

                    # Use set_value and commit directly — do NOT call survey_user_doc.save()
                    # as it would overwrite these DB changes with stale in-memory values
                    frappe.db.set_value("Survey_User", survey_assignation_id, {
                        question_times_sent_field: current_times_sent + 1,
                        question_last_sent_field: get_datetime()
                    })
                    frappe.db.commit()
            except Exception as e:
                frappe.log_error(f"Error updating times_sent for question {question_idx}: {str(e)}", "Survey Question Times Sent Error")
                raise
        
        # Restore original user and language
        frappe.set_user(current_user)
        frappe.local.lang = current_lang
        
    except Exception as e:
        # Make sure to restore original user and language even if there's an error
        if 'current_user' in locals():
            frappe.set_user(current_user)
        if 'current_lang' in locals():
            frappe.local.lang = current_lang
        print(f"Error sending survey question through Raven: {str(e)}")
        frappe.log_error(f"Error sending survey question through Raven: {str(e)}", "Survey Question Error")


def rqjob_send_questions_to_raven():
    lock_key = "send_questions_to_raven_lock"
    try:
        # Refresh lock with 1-hour expiry (safety net in case job crashes)
        frappe.cache.set_value(lock_key, True, expires_in_sec=3600)
        _do_send_questions_to_raven()
    finally:
        frappe.cache.delete_value(lock_key)


def _do_send_questions_to_raven():
    # Only fetch incomplete Survey_Users (no finished_date) to avoid reprocessing completed surveys
    existing_survey_users = frappe.get_all(
        'Survey_User',
        filters={'finished_date': ['is', 'not set']},
        fields=['name'],
    )

    for survey_user_dict in existing_survey_users:
        # Reload from DB each iteration to get fresh times_sent values
        survey_user_doc = frappe.get_doc('Survey_User', survey_user_dict.name)
        recipient_raven_user = None

        # Resolve recipient from Survey_User.user_doctype + user_document
        if not survey_user_doc.user_doctype or not survey_user_doc.user_document:
            continue
        if survey_user_doc.user_doctype == "User":
            # user_document is the Frappe User id
            if not frappe.db.exists('Raven User', survey_user_doc.user_document):
                continue
            recipient_raven_user = frappe.get_doc('Raven User', survey_user_doc.user_document)
        else:
            # Resolve the linked Frappe user from the target document (e.g., Beneficiary.frappe_user)
            if not frappe.db.exists(survey_user_doc.user_doctype, survey_user_doc.user_document):
                continue
            user_doc = frappe.get_doc(survey_user_doc.user_doctype, survey_user_doc.user_document)
            if not hasattr(user_doc, 'frappe_user') or not user_doc.frappe_user:
                continue
            if not frappe.db.exists('Raven User', user_doc.frappe_user):
                continue
            recipient_raven_user = frappe.get_doc('Raven User', user_doc.frappe_user)

       
        if not frappe.db.exists("Survey", survey_user_doc.survey):
            continue

        survey_doc = frappe.get_doc("Survey", survey_user_doc.survey)
      
        # collect all unanswered and eligible questions (respecting send limits and cooldown)
        unanswered_questions = get_all_unanswered_questions(survey_doc, survey_user_doc)

        if not unanswered_questions:
            continue

        # Resolve context once per survey assignment
        if survey_user_doc.activity and frappe.db.exists("Activity", survey_user_doc.activity):
            activity_doc = frappe.get_doc("Activity", survey_user_doc.activity)
            context = activity_doc.activity_title
        else:
            context = survey_doc.title

        # Send each unanswered question
        for q in unanswered_questions:
            question_doc = q["question"]
            question_idx = q["index"]

            # Re-check times_sent from DB (not stale in-memory doc) to catch updates
            # from concurrent execution or earlier iterations in this loop
            db_times_sent = frappe.db.get_value(
                "Survey_User", survey_user_doc.name,
                f"question{question_idx}_times_sent"
            ) or 0
            if db_times_sent >= 1:
                continue

            # Build answer options for this question
            answer_options = []
            for i in range(1, 5):  # Options 1-4
                option_field = f"option{i}_text"
                option = getattr(question_doc, option_field)
                if option:
                    answer_options.append({"option": option, "idx": i})

            question_payload = {
                "recipient_raven_user": recipient_raven_user.name,
                "type_of_user": survey_user_doc.user_doctype,
                "survey_assignation_id": survey_user_doc.name,
                "question_idx": question_idx,
                "question_text": _(question_doc.question_text),
                "answer_options": answer_options,
                "context": _(context)
            }

            # Send the survey question through Raven using interactive polls
            send_survey_question_through_raven(question_payload, survey_user_doc, question_idx)

@frappe.whitelist(methods=["POST"])
def post_question_answer():
    data = json.loads(request.data)
    user_survey_id = data.get('survey_assignation_id')
    answer_idx = data.get('answer_idx')
    question_idx = data.get('question_idx')
  
    #print(f"User Survey ID: {user_survey_id}, Answer Index: {answer_idx}  Question Index: {question_idx}", )

    if not user_survey_id or answer_idx is None:
        return {'status': 'error', 'message': 'Missing required parameters'}
    
    # Check if Survey_User exists
    if not frappe.db.exists("Survey_User", user_survey_id):
        return {'status': 'error', 'message': 'Survey User not found'}
        
    survey_user_doc = frappe.get_doc("Survey_User", user_survey_id)

    # Get the survey document
    # Check if survey exists
    if not frappe.db.exists("Survey", survey_user_doc.survey):
        return {'status': 'error', 'message': 'Survey not found'}
        
    survey_doc = frappe.get_doc("Survey", survey_user_doc.survey)
    
    # Get the question field name based on question_idx
    question_field = f"question{question_idx}"
    
    # Get the question document from the survey
    question_id = getattr(survey_doc, question_field)
    if not frappe.db.exists("Survey Question", question_id):
        return {'status': 'error', 'message': 'Survey question not found'}
    
    question_doc = frappe.get_doc("Survey Question", question_id)
    # Get the answer text based on answer_idx
    answer_field = f"option{answer_idx}_text"
    answer_text = getattr(question_doc, answer_field)

    # Update the survey user document with the answer
    setattr(survey_user_doc, question_field, answer_text)
    # Reset evaluation flag whenever an answer is changed
    try:
        frappe.db.set_value("Survey_User", survey_user_doc.name, "alarm_evaluated", 0)
    except Exception:
        pass
    survey_user_doc.save()
    frappe.db.commit()

    # If the survey is now complete, compute and store the total value and finished_date
    try:
        survey_user_doc.reload()
        if hasattr(survey_user_doc, "is_survey_complete") and survey_user_doc.is_survey_complete():
            # Compute and persist total_value on the Survey_User document
            if hasattr(survey_user_doc, "compute_total_value"):
                survey_user_doc.compute_total_value()
            # Set finished_date if not already set
            if not survey_user_doc.finished_date:
                frappe.db.set_value("Survey_User", survey_user_doc.name, "finished_date", get_datetime())
            frappe.db.commit()
    except Exception as e:
        frappe.log_error(f"Error finalizing Survey_User {survey_user_doc.name}: {str(e)}", "Survey Finalization Error (POST)")

    return {
        'status': 'success',
        'message': 'Answer recorded successfully'
    }


def handle_survey_question_response(poll_id, option_id, option_value, option_text, user_id, message_id, **kwargs):
    """
    Handle the user's response to a survey question poll
    This is the callback handler for interactive survey polls
    """
    try:
        survey_assignation_id = kwargs.get("survey_assignation_id")
        question_idx = kwargs.get("question_idx")
        context = kwargs.get("context", "Survey")
        
        if not survey_assignation_id or question_idx is None:
            frappe.log_error("Missing survey_assignation_id or question_idx in poll callback", "Survey Question Response Error")
            return
        
        # Get the survey user document
        if not frappe.db.exists("Survey_User", survey_assignation_id):
            frappe.log_error(f"Survey_User {survey_assignation_id} not found", "Survey Question Response Error")
            return
        
        survey_user_doc = frappe.get_doc("Survey_User", survey_assignation_id)
        
        # Get the survey document
        if not frappe.db.exists("Survey", survey_user_doc.survey):
            frappe.log_error(f"Survey {survey_user_doc.survey} not found", "Survey Question Response Error")
            return
        
        survey_doc = frappe.get_doc("Survey", survey_user_doc.survey)
        
        # Get beneficiary's language preference for confirmation messages
        user_lang = frappe.get_cached_value("User", user_id, "language")
        current_lang = frappe.local.lang
        if user_lang:
            frappe.local.lang = user_lang
        
        # Get the question field name based on question_idx
        question_field = f"question{question_idx}"
        
        # Get the question document from the survey
        question_id = getattr(survey_doc, question_field)
        if not frappe.db.exists("Survey Question", question_id):
            frappe.log_error(f"Survey question {question_id} not found", "Survey Question Response Error")
            return
        
        question_doc = frappe.get_doc("Survey Question", question_id)
        
        # Get the answer text based on option_value (which is the answer index)
        answer_idx = int(option_value)
        answer_field = f"option{answer_idx}_text"
        answer_text = getattr(question_doc, answer_field)
        
        # Update the survey user document with the answer
        setattr(survey_user_doc, question_field, answer_text)

        survey_user_doc.alarm_evaluated = 0
        survey_user_doc.save(ignore_permissions=True)
      
        # If this was the last required answer, compute total and mark finished
        try:
            survey_user_doc.reload()
            if hasattr(survey_user_doc, "is_survey_complete") and survey_user_doc.is_survey_complete():
                if hasattr(survey_user_doc, "compute_total_value"):
                    survey_user_doc.compute_total_value()
                if not survey_user_doc.finished_date:
                    frappe.db.set_value("Survey_User", survey_user_doc.name, "finished_date", get_datetime())
                frappe.db.commit()
        except Exception as e:
            frappe.log_error(f"Error finalizing Survey_User {survey_user_doc.name}: {str(e)}", "Survey Finalization Error (Poll)")
        
        # Prepare confirmation message
        confirmation_message = f"✅ {_('Thank you for your response!')}\n{_('Answer')}: {answer_text}"
        
        # Send confirmation message back to the user (as bot user)
        bot_user = frappe.db.get_single_value("Connectiam Global Settings", "bot_user")
        if bot_user:
            # Store current user to restore later
            current_user = frappe.session.user
            
            frappe.set_user(bot_user)
            from raven.api.raven_poll import send_poll_response_message
            send_poll_response_message(user_id, confirmation_message, poll_id)
            
            # Restore original user
            frappe.set_user(current_user)
        else:
            print("No bot_user configured for sending confirmation message")
            frappe.log_error("No bot_user configured for sending confirmation message", "Survey Question Response Error")
        
        # Log the successful response
        frappe.log_error(
            f"User {user_id} answered survey question {question_idx} in survey {survey_assignation_id}: {answer_text}",
            "Survey Question Response Success"
        )
        
        # Restore original language
        frappe.local.lang = current_lang
        
    except Exception as e:
        # Restore original language even on error
        if 'current_lang' in locals():
            frappe.local.lang = current_lang
        print(f"Error handling survey question response: {str(e)}")
        frappe.log_error(f"Error handling survey question response: {str(e)}", "Survey Question Response Error")


def get_first_unanswered_question(survey_doc, survey_user_doc):
    # returns None if all are answered or the first unanswered question and its index
    
    
    # Check each question field
    for i in range(1, 21):  # Questions 1-20
        question_field = f"question{i}"
        survey_question = getattr(survey_doc, question_field)
        
        # skip the question if it has already been sent
        times_sent_field = f"question{i}_times_sent"
        times_sent = getattr(survey_user_doc, times_sent_field) or 0
        if times_sent >= 1:
            continue

        # Check if question was sent in last 24 hours. Skip it if so.
        last_sent_field = f"question{i}_last_sent"
        last_sent = getattr(survey_user_doc, last_sent_field)
        if last_sent:
            time_since_last_sent = get_datetime() - last_sent
            if time_since_last_sent.days < 1:
                continue

        # If question is defined in survey but not answered in survey_user
        if survey_question and not getattr(survey_user_doc, question_field):
            return {
                "question": frappe.get_doc("Survey Question", survey_question),
                "index": i
            }
            
    return None

def get_all_unanswered_questions(survey_doc, survey_user_doc):
    """
    Return a list of all unanswered and eligible questions with their indices.
    Eligibility replicates the throttling rules from get_first_unanswered_question:
    - Skip questions already sent (times_sent >= 1)
    - Skip questions sent in the last 24 hours
    """
    results = []
    for i in range(1, 21):  # Questions 1-20
        question_field = f"question{i}"
        survey_question = getattr(survey_doc, question_field)

        # Skip if question exceeded send limit
        times_sent_field = f"question{i}_times_sent"
        times_sent = getattr(survey_user_doc, times_sent_field) or 0
        if times_sent >= 1:
            continue

        # Skip if question was sent in last 24 hours
        last_sent_field = f"question{i}_last_sent"
        last_sent = getattr(survey_user_doc, last_sent_field)
        if last_sent:
            time_since_last_sent = get_datetime() - last_sent
            if time_since_last_sent.days < 1:
                continue

        # If question exists in survey and not answered yet in survey_user
        if survey_question and not getattr(survey_user_doc, question_field):
            results.append({
                "question": frappe.get_doc("Survey Question", survey_question),
                "index": i
            })
    return results