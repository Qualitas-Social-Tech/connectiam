import frappe

def create_marital_statuses():
    marital_statuses = [
        "6 - Widowed",
        "5 - Divorced",
        "4 - Separated",
        "3 - Married",
        "2 - Domestic Partnership",
        "1 - Single"
    ]

    for status in marital_statuses:
        doc = frappe.get_doc({
            "doctype": "Marital Status",
            "marital_status": status
        })
        doc.insert(ignore_permissions=True)

    frappe.db.commit()
    print("Marital Statuses created successfully.")

if __name__ == "__main__":
    create_marital_statuses()

