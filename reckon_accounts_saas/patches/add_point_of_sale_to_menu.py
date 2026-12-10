import frappe


def execute():
    """Point of Sale sits first in the Sales section of the ReckonBooks menu (the Sidebar record Desk reads)."""
    if not frappe.db.exists("DocType", "Sidebar") or not frappe.db.exists("Sidebar", "Accounts SaaS"):
        return
    doc = frappe.get_doc("Sidebar", "Accounts SaaS")
    rows = list(doc.get("items") or [])
    if any((r.get("link_to") or "") == "point-of-sale" for r in rows):
        return
    anchor = next((i for i, r in enumerate(rows) if (r.get("link_to") or "") == "Sales Invoice"), None)
    if anchor is None:
        return
    model = rows[anchor]
    doc.append(
        "items",
        {
            "label": "Point of Sale",
            "type": "Link",
            "link_type": "Page",
            "link_to": "point-of-sale",
            "icon": "shopping-cart",
            "child": model.get("child") or 0,
            "indent": model.get("indent") or 0,
            "collapsible": 1,
            "show_arrow": 0,
        },
    )
    rows = list(doc.get("items"))
    new = rows.pop()
    rows.insert(anchor, new)
    for n, row in enumerate(rows, start=1):
        row.idx = n
    doc.set("items", rows)
    doc.flags.ignore_permissions = True
    doc.save()
    frappe.clear_cache()
