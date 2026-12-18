frappe.provide('connectiam.calendar_button');

connectiam.calendar_button = {
    init: function() {
        // Ensure DOM is ready and then try to add the button
        $(document).ready(function() {
            connectiam.calendar_button.add_button();
        });
    },

    add_button: function() {
        // Find the user dropdown to place our button before it on the right side
        var $user_dropdown = $('.dropdown-navbar-user');

        if (!$user_dropdown.length) {
            // Retry shortly if navbar not yet rendered
            setTimeout(connectiam.calendar_button.add_button, 500);
            return;
        }

        // Avoid duplicates
        if ($('.navbar-calendar-button').length) {
            return;
        }

        // Create the calendar nav item
        var calendarLabel = __("Calendar");
        var $calendarItem = $(
            '<li class="nav-item navbar-calendar-button">\
                <a class="nav-link btn-reset" href="/app/calendar_view" aria-label="' + calendarLabel + '">\
                    <span>\
                        <i class="fa fa-calendar"></i>\
                        <span class="d-none d-md-inline">' + calendarLabel + '</span>\
                    </span>\
                </a>\
            </li>'
        );

        // Insert before the user dropdown for right alignment
        $calendarItem.insertBefore($user_dropdown);
    }
};

// Initialize after boot/ajax to ensure session and navbar are ready
frappe.after_ajax(function() {
    connectiam.calendar_button.init();
}); 