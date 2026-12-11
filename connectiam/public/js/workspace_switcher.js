// Workspace Switcher
// This script adds a workspace switcher dropdown to the Frappe navbar for admin users
// remember to bump the version in the hooks.py file when you make changes in this file and run
// bench build --app connectiam to build it. If the version is not bumped, the changes will not be applied.
frappe.provide('connectiam.workspace_switcher');

connectiam.workspace_switcher = {
    init: function() {
        // Debug session information
        console.log("Workspace switcher init called");
        console.log("Session user:", frappe.session.user);
        
        // Fallback: hydrate global from persisted value if present
        if (!window.connectiam_workspace) {
            try {
                window.connectiam_workspace = localStorage.getItem('connectiam_workspace') || '';
            } catch (e) {
                window.connectiam_workspace = '';
            }
        }

        // Go directly to server-side API for all checks
        this.checkServerSideRoles();
    },
    
    // Check roles using server-side API exclusively
    checkServerSideRoles: function() {
        console.log("Checking roles via server API");
        
        frappe.call({
            method: 'connectiam.api.workspace_api.get_user_workspace_info',
            callback: function(response) {
                // Log the full response for debugging
                console.log("Server API full response:", response);
                
                if (response.message && response.message.success) {
                    console.log("Workspace API response:", response.message);
                    console.log("Server says user is:", response.message.user);
                    console.log("Roles from server:", response.message.roles);
                    console.log("Is admin according to server:", response.message.is_admin);

                    // Persist current workspace in a global + localStorage for client-only expressions
                    var ws = (response.message.current_workspace || '').toString();
                    try { localStorage.setItem('connectiam_workspace', ws); } catch (e) {}
                    window.connectiam_workspace = ws;
                    
                    // If user is admin according to server, show the workspace switcher
                    if (response.message.is_admin) {
                        console.log("User is admin according to server, adding workspace dropdown");
                        
                        // Add the workspace switcher after the page is fully rendered
                        $(document).ready(function() {
                            console.log("Document ready, adding workspace dropdown");
                            connectiam.workspace_switcher.add_workspace_dropdown(response.message);
                        });
                    } else {
                        console.log("User doesn't have any required admin roles according to server");
                    }
                } else {
                    console.error("Error getting workspace info from server:", 
                        response.message ? response.message.message : "Unknown error");
                }
            },
            error: function(xhr, status) {
                console.error("API call failed:", status, xhr);
            }
        });
    },
    
    add_workspace_dropdown: function(serverData) {
        console.log("Adding workspace dropdown");
        // Look for the user dropdown in the navbar
        let $user_dropdown = $('.dropdown-navbar-user');
        
        if (!$user_dropdown.length) {
            // If not found, try again in a moment
            console.log("User dropdown not found, retrying in 1 second");
            setTimeout(function() {
                connectiam.workspace_switcher.add_workspace_dropdown(serverData);
            }, 1000);
            return;
        }
        
        // First check if we already added the dropdown to avoid duplicates
        if ($('.dropdown-workspace-switcher').length) {
            console.log("Workspace dropdown already exists");
            return;
        }
        
        // Get current workspace from server data
        let current_workspace = '';
        
        if (serverData && serverData.current_workspace) {
            current_workspace = serverData.current_workspace;
            console.log("Using current workspace from server data:", current_workspace);
        }

        // Sync the global/local copy here as well (defensive)
        try { localStorage.setItem('connectiam_workspace', current_workspace || ''); } catch (e) {}
        window.connectiam_workspace = current_workspace || '';
        
        // Create the workspace switcher dropdown
        let $dropdown = $(`
            <li class="nav-item dropdown dropdown-workspace-switcher">
                <button class="btn-reset nav-link" data-toggle="dropdown" aria-label="Workspace Switcher">
                    <span>
                        <i class="fa fa-building"></i>
                        <span class="current-workspace-name">${frappe.ellipsis(current_workspace, 10)}</span>
                        <svg class="es-icon icon-xs"><use href="#es-line-down"></use></svg>
                    </span>
                </button>
                <div class="dropdown-menu dropdown-menu-right workspace-dropdown" role="menu">
                    <div class="workspace-list"></div>
                </div>
            </li>
        `);
        
        // Insert before the user dropdown
        $dropdown.insertBefore($user_dropdown);
        console.log("Workspace dropdown added to navbar");
        
        // Use workspaces from server data if available
        if (serverData && serverData.available_workspaces && serverData.available_workspaces.length) {
            console.log("Using workspaces from server data:", serverData.available_workspaces);
            this.render_workspace_list(serverData.available_workspaces, current_workspace);
        } else {
            // Otherwise fetch them
            console.log("No workspaces in server data, fetching them");
            this.fetch_workspaces(current_workspace);
        }
    },
    
    fetch_workspaces: function(current_workspace) {
        console.log("Fetching available workspaces");
        frappe.call({
            method: 'frappe.client.get_list',
            args: {
                doctype: 'Connectiam Workspace',
                fields: ['name', 'display_name'],
                order_by: 'display_name asc'
            },
            callback: function(response) {
                if (response.message) {
                    console.log("Workspaces fetched:", response.message);
                    connectiam.workspace_switcher.render_workspace_list(response.message, current_workspace);
                } else {
                    console.error("No workspaces returned from API");
                }
            },
            error: function(xhr, status) {
                console.error("Error fetching workspaces:", status);
            }
        });
    },
    
    render_workspace_list: function(workspaces, current_workspace) {
        let $workspace_list = $('.workspace-list');
        
        if (!$workspace_list.length) {
            console.error("Workspace list container not found");
            return;
        }
        
        $workspace_list.empty();
        
        console.log("Rendering workspace list with current_workspace:", current_workspace);
        
        // Add each workspace as a dropdown item
        workspaces.forEach(function(workspace) {
            let display_name = workspace.display_name || workspace.name;
            let is_active = workspace.name === current_workspace;
            
            let $item = $(`
                <a class="dropdown-item ${is_active ? 'active' : ''}" href="#" data-workspace="${workspace.name}">
                    ${display_name}
                    ${is_active ? '<i class="fa fa-check"></i>' : ''}
                </a>
            `);
            
            $workspace_list.append($item);
            
            // Add click handler
            $item.click(function(e) {
                e.preventDefault();
                let workspace_name = $(this).data('workspace');
                connectiam.workspace_switcher.switch_workspace(workspace_name);
            });
        });
        
        console.log("Workspace list rendered with", workspaces.length, "items");
    },
    
    switch_workspace: function(workspace_name) {
        console.log("Switching workspace to:", workspace_name);
        // Persist immediately so client expressions update ASAP
        try { localStorage.setItem('connectiam_workspace', workspace_name || ''); } catch (e) {}
        window.connectiam_workspace = workspace_name || '';

        frappe.call({
            method: 'frappe.client.get',
            args: {
                doctype: 'Connectiam Workspace Member',
                filters: {
                    'user': frappe.session.user
                }
            },
            callback: function(response) {
                if (response.message) {
                    let doc = response.message;
                    doc.workspace = workspace_name;
                    
                    frappe.call({
                        method: 'frappe.client.save',
                        args: {
                            doc: doc
                        },
                        callback: function(r) {
                            if (r.message) {
                                frappe.show_alert({
                                    message: __("Switching workspace to {0}", [workspace_name]),
                                    indicator: 'green'
                                });
                                
                                // Reload the page to apply changes
                                setTimeout(function() {
                                    window.location.reload();
                                }, 300);
                            } else {
                                console.error("Error saving workspace member:", r);
                            }
                        }
                    });
                } else {
                    // If no member record exists, create one
                    console.log("No workspace member record exists, creating one");
                    let doc = {
                        doctype: 'Connectiam Workspace Member',
                        user: frappe.session.user,
                        workspace: workspace_name
                    };
                    
                    frappe.call({
                        method: 'frappe.client.insert',
                        args: {
                            doc: doc
                        },
                        callback: function(r) {
                            if (r.message) {
                                frappe.show_alert({
                                    message: __("Switching workspace to {0}", [workspace_name]),
                                    indicator: 'green'
                                });
                                
                                // Reload the page to apply changes
                                setTimeout(function() {
                                    window.location.reload();
                                }, 300);
                            } else {
                                console.error("Error creating workspace member:", r);
                            }
                        }
                    });
                }
            }
        });
    }
};

// Initialize the workspace switcher
frappe.after_ajax(function() {
    connectiam.workspace_switcher.init();
}); 