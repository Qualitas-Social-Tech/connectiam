import frappe

def create_relative_types():
    relative_types = [
        "Cousin",
        "Brother-in-law or Sister-in-law",
        "Brother or Sister",
        "Nephew or Niece",
        "Partner",
        "Friend",
        "Nobody",
        "Neighbor",
        "Son/Daughter",
        "Mother",
        "Father"
    ]

    for relative_type in relative_types:
        doc = frappe.get_doc({
            "doctype": "Relative Type",
            "relative_type": relative_type
        })
        doc.insert(ignore_permissions=True)

    frappe.db.commit()
    print("Relative Types created successfully.")

if __name__ == "__main__":
    create_relative_types()