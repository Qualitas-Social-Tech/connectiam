import frappe

def create_education_levels():
    education_levels = [
        "4 - Bachelor's Degree",
        "3 - Secondary Education",
        "2 - Primary Education",
        "1 - No Formal Education"
    ]

    for level in education_levels:
        doc = frappe.get_doc({
            "doctype": "Level of Education",
            "education_level": level
        })
        doc.insert(ignore_permissions=True)

    frappe.db.commit()
    print("Education Levels created successfully.")

if __name__ == "__main__":
    create_education_levels()