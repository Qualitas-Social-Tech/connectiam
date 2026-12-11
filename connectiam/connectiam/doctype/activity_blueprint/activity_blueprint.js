frappe.ui.form.on('Activity Blueprint', {
    refresh: function(frm) {
        // Add custom buttons or actions here if needed
        
        // Set field visibility based on initial values
        frm.trigger('accessibility');
        frm.trigger('blueprint_type');
        renderFirstImage(frm);
    },
    
    blueprint_type: function(frm) {
        // Handle blueprint type change
        if (frm.doc.blueprint_type === 'Walk') {
            // Show and require all address fields for Walk type
            frm.set_df_property('place', 'hidden', 0);
            frm.set_df_property('place', 'reqd', 1);
            frm.set_df_property('address', 'hidden', 0);
            frm.set_df_property('address', 'reqd', 1);
            frm.set_df_property('destination_place', 'hidden', 0);
            frm.set_df_property('destination_place', 'reqd', 1);
            frm.set_df_property('destination_address', 'hidden', 0);
            frm.set_df_property('destination_address', 'reqd', 1);
        } else {
            // Hide and make optional all address fields for other types
            frm.set_df_property('place', 'hidden', 1);
            frm.set_df_property('place', 'reqd', 0);
            frm.set_df_property('address', 'hidden', 1);
            frm.set_df_property('address', 'reqd', 0);
            frm.set_df_property('destination_place', 'hidden', 1);
            frm.set_df_property('destination_place', 'reqd', 0);
            frm.set_df_property('destination_address', 'hidden', 1);
            frm.set_df_property('destination_address', 'reqd', 0);
        }
    },
    
    accessibility: function(frm) {
        // Explicitly handle visibility of accessibility_notes field
        frm.set_df_property('accessibility_notes', 'hidden', !frm.doc.accessibility);
    }
    
}); 

// Renders the first image from the image_urls field
const renderFirstImage = (frm) => {
    const { image, title } = frm.doc;
    const wrapper = frm.fields_dict['image_html'].wrapper;

    if (image) {
        wrapper.innerHTML = `<img src="${image}" alt="${title || 'Activity image'}" style="width:350px; border-radius:8px;">`;
    } else {
        wrapper.innerHTML = "";
    }
};
