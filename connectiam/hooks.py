app_name = "connectiam"
app_title = "Connectiam"
app_publisher = "QualitasSocialTech"
app_description = "Platform for managing social services organizations"
app_email = ""
app_license = "mit"

# Migration hooks
after_migrate = "connectiam.bot_setup.after_migrate"

# Add user roles to bootinfo
extend_bootinfo = "connectiam.boot.boot_session"

# Make sure API endpoints are properly exposed
has_api = True
api_version = 1

# export fixtures by running the command below. 
# Exported fixtures will be in the app's fixtures folder as json, and  the documents will be created
# when the app is installed
# when you edit documents, you have to manually run the command to update the fixtures
# run bench migrate and then run:
# bench --site development.localhost export-fixtures
fixtures = [
	"Age Range",
	"User Gender",
	"Level of Education",
	"ID Document Type",
	"Relative Type",
	"Marital Status",
	"Deregistration Motive",
	"Social Network Platform",
	"Support Type",
	"Chronic Illness",
	"Community Access Challenge",
	"Activity Blueprint Type"
]


ignore_links_on_delete = [
    "Beneficiary_Activity",
    "Beneficiary",
    "Volunteer",
    "Coordinator",
    "Activity",
    "Community Agent",
    "Survey_User",
    "Qualitative Interview",
    "Reminder",
    "Survey Scheduling",
    "Notification Settings",
    "Calendar Event",
]

# required_apps = []
#
# Includes in <head>
# ------------------

# include js, css files in header of desk.html
# app_include_css = "/assets/connectiam/css/connectiam.css"
# app_include_js = "/assets/connectiam/js/connectiam.js"
app_include_js = [
	'assets/frappe/js/lib/fullcalendar/fullcalendar.min.js',
	'/assets/connectiam/js/connectiam_boot.js?v=1',
	'/assets/connectiam/js/workspace_switcher.js?v=4',
	'/assets/connectiam/js/calendar_button.js?v=2',
	'https://cdn.jsdelivr.net/npm/echarts@5/dist/echarts.min.js',
]
app_include_css = [
	'assets/frappe/js/lib/fullcalendar/fullcalendar.min.css',
	'/assets/connectiam/css/workspace_switcher.css',
	'/assets/connectiam/css/calendar_button.css',
]

# include js, css files in header of web template
# web_include_css = "/assets/connectiam/css/connectiam.css"
# web_include_js = "/assets/connectiam/js/connectiam.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "connectiam/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
# doctype_js = {"doctype" : "public/js/doctype.js"}
# doctype_list_js = {"doctype" : "public/js/doctype_list.js"}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Svg Icons
# ------------------
# include app icons in desk
# app_include_icons = "connectiam/public/icons.svg"

# Home Pages
# ----------

# application home page (will override Website Settings)
# home_page = "login"

# website user home page (by Role)
# role_home_page = {
# 	"Role": "home_page"
# }

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# Jinja
# ----------

# add methods and filters to jinja environment
# jinja = {
# 	"methods": "connectiam.utils.jinja_methods",
# 	"filters": "connectiam.utils.jinja_filters"
# }

# Installation
# ------------

# before_install = "connectiam.install.before_install"
# after_install = "connectiam.install.after_install"

# Uninstallation
# ------------

# before_uninstall = "connectiam.uninstall.before_uninstall"
# after_uninstall = "connectiam.uninstall.after_uninstall"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

# before_app_install = "connectiam.utils.before_app_install"
# after_app_install = "connectiam.utils.after_app_install"

# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

# before_app_uninstall = "connectiam.utils.before_app_uninstall"
# after_app_uninstall = "connectiam.utils.after_app_uninstall"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "connectiam.notifications.get_notification_config"

# Permissions
# -----------
# Permissions evaluated in scripted ways

# what documents can be queried in a get_list request
# this is used to filter the documents that are shown in a list view
permission_query_conditions = {
	"Beneficiary": "connectiam.permissions.beneficiary_query_permission",
	"Community Agent": "connectiam.permissions.community_agent_query_permission",
    "Activity": "connectiam.permissions.activity_query_permission",
    "Volunteer": "connectiam.permissions.volunteer_query_permission",
    "Dynamizer": "connectiam.permissions.dynamizer_query_permission",
    "Referent": "connectiam.permissions.referent_query_permission",
    "Survey_User": "connectiam.permissions.survey_user_query_permission",
    "Beneficiary_Activity": "connectiam.permissions.beneficiary_activity_query_permission",
    "Entity - Volunteer Commitment": "connectiam.permissions.entity_volunteer_commitment_query_permission",
    "Comunity Agent Commitment": "connectiam.permissions.community_agent_commitment_query_permission",
    "Qualitative Interview": "connectiam.permissions.qualitative_interview_query_permission",
    "Activity Blueprint": "connectiam.permissions.activity_blueprint_query_permission",
    "Survey": "connectiam.permissions.survey_query_permission",
    "Survey Scheduling": "connectiam.permissions.survey_scheduling_query_permission",
    "User": "connectiam.permissions.user_query_permission",
    "Raven User": "connectiam.permissions.raven_user_query_permission",
    "Coordinator": "connectiam.permissions.coordinator_query_permission",
    "Survey Question": "connectiam.permissions.survey_question_query_permission",
    "Hobby": "connectiam.permissions.hobby_query_permission",
    "General Communication": "connectiam.permissions.general_communication_query_permission",
    "Expertise": "connectiam.permissions.expertise_query_permission",
    "Skill": "connectiam.permissions.skill_query_permission",
    "Calendar Event": "connectiam.permissions.calendar_event_query_permission",
    "Community Agent Type": "connectiam.permissions.community_agent_type_query_permission",
    "Contribution Type": "connectiam.permissions.contribution_type_query_permission",
    "Service": "connectiam.permissions.service_query_permission",
    "Resource": "connectiam.permissions.resource_query_permission",
    "Collective": "connectiam.permissions.collective_query_permission",
    "Program Phase": "connectiam.permissions.program_phase_query_permission",
    "Custom Field": "connectiam.permissions.custom_field_query_permission",
    "Community": "connectiam.permissions.community_query_permission",
    "Role": "connectiam.permissions.role_query_permission",
}

# for read, delete, write, create of especific documents. 
# Read means you can see the document in a get_doc request
has_permission = {
	"Beneficiary": "connectiam.permissions.beneficiary_has_permission",
	"Community Agent": "connectiam.permissions.community_agent_has_permission",
    "Activity": "connectiam.permissions.activity_has_permission",
    "Volunteer": "connectiam.permissions.volunteer_has_permission",
    "Dynamizer": "connectiam.permissions.dynamizer_has_permission",
    "Referent": "connectiam.permissions.referent_has_permission",
    "Survey_User": "connectiam.permissions.survey_user_has_permission",
    "Beneficiary_Activity": "connectiam.permissions.beneficiary_activity_has_permission",
    "Entity - Volunteer Commitment": "connectiam.permissions.entity_volunteer_commitment_has_permission",
    "Comunity Agent Commitment": "connectiam.permissions.community_agent_commitment_has_permission",
    "Qualitative Interview": "connectiam.permissions.qualitative_interview_has_permission",
    "Activity Blueprint": "connectiam.permissions.activity_blueprint_has_permission",
    "Survey": "connectiam.permissions.survey_has_permission",
    "Hobby": "connectiam.permissions.hobby_has_permission",
    "Expertise": "connectiam.permissions.expertise_has_permission",
    "Skill": "connectiam.permissions.skill_has_permission",
    "Survey Scheduling": "connectiam.permissions.survey_scheduling_has_permission",
    "User": "connectiam.permissions.user_has_permission",
    "Raven User": "connectiam.permissions.raven_user_has_permission",
    "Coordinator": "connectiam.permissions.coordinator_has_permission",
    "Survey Question": "connectiam.permissions.survey_question_query_permission",
    "Community Agent Type": "connectiam.permissions.community_agent_type_has_permission",
    "Contribution Type": "connectiam.permissions.contribution_type_has_permission",
    "Calendar Event": "connectiam.permissions.calendar_event_has_permission",
    "General Communication": "connectiam.permissions.general_communication_has_permission",
    "Service": "connectiam.permissions.service_has_permission",
    "Resource": "connectiam.permissions.resource_has_permission",
    "Collective": "connectiam.permissions.collective_has_permission",
    "Program Phase": "connectiam.permissions.program_phase_has_permission",
    "Custom Field": "connectiam.permissions.custom_field_has_permission",
    "Community": "connectiam.permissions.community_has_permission",
    "Role": "connectiam.permissions.role_has_permission",
}

# DocType Class
# ---------------
# Override standard doctype classes

# override_doctype_class = {
# 	"User": "connectiam.overrides.user"
# }

# Document Events
# ---------------
# Hook on document methods and events

doc_events = {
	"User": {
		"after_insert": "connectiam.integration_hooks.integration_hooks.on_user_after_insert",
		"on_update": "connectiam.bot_setup.on_user_save",
        "on_trash": "connectiam.integration_hooks.integration_hooks.on_user_trashed"
	},
    "Beneficiary": {
		"after_insert": "connectiam.integration_hooks.integration_hooks.on_chat_user_doctype_created",
        "on_trash": "connectiam.integration_hooks.integration_hooks.on_chat_user_doctype_trashed",
        "on_update": "connectiam.integration_hooks.integration_hooks.on_chat_user_doctype_updated",
	},
	"Volunteer": {
		"after_insert": "connectiam.integration_hooks.integration_hooks.on_chat_user_doctype_created",
        "on_trash": "connectiam.integration_hooks.integration_hooks.on_chat_user_doctype_trashed",
        "on_update": "connectiam.integration_hooks.integration_hooks.on_chat_user_doctype_updated", 
	},
    "Dynamizer": {
		"after_insert": "connectiam.integration_hooks.integration_hooks.on_chat_user_doctype_created",
        "on_trash": "connectiam.integration_hooks.integration_hooks.on_chat_user_doctype_trashed",
        "on_update": "connectiam.integration_hooks.integration_hooks.on_chat_user_doctype_updated", 
    },
    "Referent": {
		"after_insert": "connectiam.integration_hooks.integration_hooks.on_chat_user_doctype_created",
        "on_trash": "connectiam.integration_hooks.integration_hooks.on_chat_user_doctype_trashed",
        "on_update": "connectiam.integration_hooks.integration_hooks.on_chat_user_doctype_updated", 
    },
    "Coordinator": {
		"after_insert": "connectiam.integration_hooks.integration_hooks.on_chat_user_doctype_created",
        "on_trash": "connectiam.integration_hooks.integration_hooks.on_chat_user_doctype_trashed" 
	},
    "Raven User": {
        "on_update": [
            "connectiam.connectiam.doctype.beneficiary.beneficiary.update_beneficiary_image_on_raven_user_update",
            "connectiam.connectiam.doctype.volunteer.volunteer.update_volunteer_image_on_raven_user_update",
            "connectiam.connectiam.doctype.dynamizer.dynamizer.update_dynamizer_image_on_raven_user_update",
            "connectiam.connectiam.doctype.referent.referent.update_referent_image_on_raven_user_update"
        ]
    },
    "Connectiam Global Settings": {
        "on_update": "connectiam.api.bot_status.ensure_bot_user_always_online"
    },
    "Custom Field": {
        "after_insert": "connectiam.custom_hooks.custom_field_hooks.link_to_workspace",
        "on_trash": "connectiam.custom_hooks.custom_field_hooks.unlink_from_workspace"
    }
}

# Scheduled Tasks
# ---------------

# Tasks must be on one section, if they are on more than one, it will only run the first one
scheduler_events = {
	#"all": [
	#	"connectiam.tasks.all"
	#],
	"daily": [
		"connectiam.api.overdue_survey_alerts.process_overdue_surveys_for_referents",
	],
    "hourly": [
            "connectiam.api.survey_api.scheduled_assign_surveys",
			"connectiam.api.activity_reminders.send_activity_reminders",
	],
    "cron": {
        "* * * * *": [
        ],
        "*/10 * * * *": [
            "connectiam.api.bot_status.keep_bot_user_online",
            "connectiam.api.survey_scheduling_scheduler.scheduled_process_survey_scheduling",
            "connectiam.api.survey_api.schedule_send_questions_to_raven",
            "connectiam.api.beneficiary_absence_workflow.scheduled_absence_workflow_tick",
            "connectiam.api.survey_alarms.schedule_evaluate_survey_alarms",
            "connectiam.api.activity_channel_archiver.process_activity_channels_archival"
        ],
        #"*/5 * * * *": [
           
        #],
        # Run the archival check at 12:00, 15:00 and 17:00 every day
        #"0 12,15,17 * * *": [
         #   
        #],
        # Survey alarms at 10:00 and 22:00 every day
        #"0 10,22 * * *": [
        #    "connectiam.api.survey_api.schedule_evaluate_survey_alarms",
        #],
    },
	#"weekly": [
	#	"connectiam.tasks.weekly"
	#],
	#"monthly": [
		#"connectiam.tasks.monthly"
	#],
}



# Testing
# -------

# before_tests = "connectiam.install.before_tests"

# Overriding Methods
# ------------------------------
#
# override_whitelisted_methods = {
# 	"frappe.desk.doctype.event.event.get_events": "connectiam.event.get_events"
# }
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
# 	"Task": "connectiam.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# ignore_links_on_delete = ["Communication", "ToDo"]

# Request Events
# ----------------
# before_request = ["connectiam.utils.before_request"]
# after_request = ["connectiam.utils.after_request"]

# Job Events
# ----------
# before_job = ["connectiam.utils.before_job"]
# after_job = ["connectiam.utils.after_job"]

# User Data Protection
# --------------------

# user_data_fields = [
# 	{
# 		"doctype": "{doctype_1}",
# 		"filter_by": "{filter_by}",
# 		"redact_fields": ["{field_1}", "{field_2}"],
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_2}",
# 		"filter_by": "{filter_by}",
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_3}",
# 		"strict": False,
# 	},
# 	{
# 		"doctype": "{doctype_4}"
# 	}
# ]

# Authentication and authorization
# --------------------------------

# auth_hooks = [
# 	"connectiam.auth.validate"
# ]

# Automatically update python controller files with type annotations for this app.
# export_python_type_annotations = True

# default_log_clearing_doctypes = {
# 	"Logging DocType Name": 30  # days to retain logs
# }

