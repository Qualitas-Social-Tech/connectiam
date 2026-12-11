# Workspace Switcher

This component adds a workspace switcher dropdown to the Frappe navbar for admin users. It allows administrators to switch between different Connectiam workspaces.

## Features

- Displays a dropdown in the navbar for admin users
- Shows the current workspace name
- Allows switching between available workspaces
- Automatically reloads the page after switching workspaces

## Requirements

- User must have one of these roles: 'Administrator', 'System Manager', or "Connectia'm Administrator"
- The Connectiam Workspace doctype must be set up in the system

## Implementation Details

The workspace switcher uses two methods to check if a user is an admin:

1. **Direct role check**: Using `frappe.user.has_role()` - This works even when `frappe.user.roles` is undefined
2. **Server-side check**: Using the `get_user_workspace_info` API endpoint as a fallback

The implementation handles a specific edge case where `frappe.user.roles` may be undefined while `frappe.user.has_role()` still works correctly.

## Debugging

If the workspace switcher is not appearing in Frappe Cloud or other environments, you can use the debugging tools provided:

### Console Logs

The script includes extensive console logging. Open your browser's developer tools console to see these logs.

### Common Issues

1. **Workspace switcher not appearing for non-Administrator users**:
   - Check if the user has the required roles ('Administrator', 'System Manager', or "Connectia'm Administrator")
   - Verify that the `frappe.user.has_role()` function works correctly (even if `frappe.user.roles` is undefined)

2. **Console logs showing `frappe.user.roles` as undefined**:
   - This is a known issue in some Frappe environments
   - The script handles this by using `frappe.user.has_role()` directly instead of checking the roles array
   - The workspace switcher should still work despite this issue

3. **API errors**:
   - Check if the `connectiam.api.workspace_api.get_user_workspace_info` endpoint is accessible
   - Verify that the user has permissions to call this method

## Troubleshooting

1. Clear your browser cache
2. Check the server logs for any errors related to the workspace API
3. Verify that the CSS file is properly loaded by checking the network tab in developer tools 