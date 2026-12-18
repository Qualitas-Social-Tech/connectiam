import frappe
from frappe.model.document import Document

class ActivityBlueprintType(Document):
    def validate(self):
        # This method can be used to add validation logic if needed
        pass

    def before_save(self):
        # Ensure the name is set to the blueprint_type value
        if self.blueprint_type:
            self.name = self.blueprint_type 