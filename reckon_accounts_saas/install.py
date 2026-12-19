"""Install and migrate: roles, master owner fields, Desk navigation, user repair."""

from __future__ import annotations

import json
from pathlib import Path

import frappe

from reckon_accounts_saas.constants import (
    MASTER_COMPANY_FIELD,
    MASTER_INSERT_AFTER,
    OWNED_MASTERS,
    SAAS_ROLES,
    SHARED_OR_OWNED_MASTERS,
    WORKSPACE_SIDEBAR,
)

MODULE = "Accounts SaaS"
# Frappe looks for the file at <app>/workspace_sidebar/<frappe.scrub(name)>.json.
SIDEBAR_FILE = Path(__file__).parent / "workspace_sidebar" / "accounts_saas.json"


def after_install() -> None:
    after_migrate()


def after_migrate() -> None:
    setup_roles()
    ensure_master_owner_fields()
    ensure_office_expense_link_field()
    backfill_contact_owners()
    ensure_workspace_sidebar()
    ensure_custom_sidebar()
    from reckon_accounts_saas.access import backfill_accounts_users

    backfill_accounts_users()


def setup_roles() -> None:
    for role in SAAS_ROLES:
        if not frappe.db.exists("Role", role):
            frappe.get_doc(
                {"doctype": "Role", "role_name": role, "desk_access": 1, "is_custom": 1}
            ).insert(ignore_permissions=True)
        else:
            frappe.db.set_value("Role", role, {"desk_access": 1, "home_page": ""})


def ensure_master_owner_fields() -> None:
    """Add the shared ``rd_company`` owner field to masters without a company.

    Reckon Distribution installs the same field on Customer, Supplier, Item,
    Price List and Item Price; whichever app runs first creates it.
    """
    for doctype in OWNED_MASTERS + SHARED_OR_OWNED_MASTERS:
        if not frappe.db.exists("DocType", doctype):
            continue
        if not frappe.db.exists("Custom Field", {"dt": doctype, "fieldname": MASTER_COMPANY_FIELD}):
            frappe.get_doc(
                {
                    "doctype": "Custom Field",
                    "dt": doctype,
                    "fieldname": MASTER_COMPANY_FIELD,
                    "label": "Company",
                    "fieldtype": "Link",
                    "options": "Company",
                    "read_only": 1,
                    "in_standard_filter": 1,
                    "search_index": 1,
                    "insert_after": MASTER_INSERT_AFTER.get(doctype),
                }
            ).insert(ignore_permissions=True)
            frappe.clear_cache(doctype=doctype)


def ensure_office_expense_link_field() -> None:
    """Add Payment Entry's ``rd_office_expense`` link, which the controller needs.

    The field also ships as a fixture, but fixture sync does not reliably create it:
    on this site it is still missing after a migrate that reports syncing fixtures,
    while importing the same file by hand creates it. Without the field the Payment
    Entry controller cannot tell an Office Expense payment from an ordinary one, so
    it falls through to ERPNext, which rejects the party-less entry with "Party Type
    is mandatory" and no office expense can be submitted. Get-or-create, so running
    it every migrate costs nothing.
    """
    if not frappe.db.exists("DocType", "Office Expense"):
        return
    if frappe.db.exists("Custom Field", {"dt": "Payment Entry", "fieldname": "rd_office_expense"}):
        return
    frappe.get_doc(
        {
            "doctype": "Custom Field",
            "dt": "Payment Entry",
            "fieldname": "rd_office_expense",
            "label": "Office Expense",
            "fieldtype": "Link",
            "options": "Office Expense",
            "insert_after": "payment_type",
            "hidden": 1,
            "read_only": 1,
            "no_copy": 1,
        }
    ).insert(ignore_permissions=True)
    frappe.clear_cache(doctype="Payment Entry")


def backfill_contact_owners() -> None:
    """Give unowned Addresses and Contacts the owner of the party they belong to."""
    for doctype in ("Address", "Contact"):
        if not frappe.db.has_column(doctype, MASTER_COMPANY_FIELD):
            continue
        rows = frappe.get_all(
            "Dynamic Link",
            filters={"parenttype": doctype, "link_doctype": ["in", ["Customer", "Supplier"]]},
            fields=["parent", "link_doctype", "link_name"],
        )
        for row in rows:
            if frappe.db.get_value(doctype, row.parent, MASTER_COMPANY_FIELD):
                continue
            owner = frappe.db.get_value(row.link_doctype, row.link_name, MASTER_COMPANY_FIELD)
            if owner:
                frappe.db.set_value(doctype, row.parent, MASTER_COMPANY_FIELD, owner, update_modified=False)


def ensure_workspace_sidebar() -> None:
    """Frappe v16 left rail for the Accounts SaaS pages, kept in step with the shipped file."""
    if not frappe.db.exists("DocType", "Workspace Sidebar"):
        return
    definition = workspace_sidebar_doc()
    # Frappe v16 names a Workspace Sidebar from its title, so the name the file asks
    # for ("Accounts SaaS") is not the name of the record it created ("ReckonBooks").
    # Look for both, or migrate tries to insert a second rail and hits a duplicate.
    existing = frappe.db.exists("Workspace Sidebar", WORKSPACE_SIDEBAR) or frappe.db.exists(
        "Workspace Sidebar", {"title": definition.get("title")}
    )
    if existing:
        sidebar = frappe.get_doc("Workspace Sidebar", existing)
        sidebar.set("items", definition["items"])
        sidebar.header_icon = definition["header_icon"]
        sidebar.title = definition.get("title") or sidebar.title
        sidebar.save(ignore_permissions=True)
    else:
        frappe.get_doc(definition).insert(ignore_permissions=True, ignore_links=True)


def workspace_sidebar_doc() -> dict:
    """The rail shipped in ``workspace_sidebar/accounts_saas.json``, minus links this site lacks.

    The file is the single source of truth. Frappe v16 imports it on migrate, and its orphan
    sweep deletes a standard Workspace Sidebar whose app has no
    ``<app>/workspace_sidebar/<scrubbed name>.json``, so the rail must not live only in code.
    """
    definition = json.loads(SIDEBAR_FILE.read_text(encoding="utf-8"))
    definition.pop("modified", None)
    definition["items"] = [
        item
        for item in definition["items"]
        if item["type"] != "Link" or frappe.db.exists(item["link_type"], item["link_to"])
    ]
    return definition


# What a hidden reference row keeps of the base item it stands for.
REFERENCE_KEYS = ("type", "label", "link_type", "link_to", "url", "filters")


def _computed_base() -> tuple[list[dict], object]:
    """Frappe 16 builds a base sidebar from the module's own contents. None before 16."""
    try:
        from frappe.desk.doctype.sidebar.sidebar import get_computed_base, item_key
    except ImportError:
        return [], None
    return list((get_computed_base(MODULE) or {}).get("rows") or []), item_key


def ensure_custom_sidebar() -> None:
    """Write the rail into the model Frappe 16 actually reads: Sidebar / Custom Sidebar.

    ``Workspace Sidebar`` is the archive format. Frappe 16 converts it to the live model in the
    one-time patch ``frappe.patches.v16_0.convert_custom_sidebars``, and a fresh site logs that
    patch at install, long before this app's rows exist - so they were never converted. With no
    Sidebar record the desk falls back to the computed base, which is why ReckonBooks showed only
    Office Expense, its settings and a Pages heading instead of the 46 items shipped here.

    The shipped file stays the single source of truth; this only mirrors it into the live model.
    """
    if not frappe.db.exists("DocType", "Custom Sidebar"):
        return

    definition = workspace_sidebar_doc()
    items = [dict(item, added=1) for item in definition["items"]]

    base_rows, key_of = _computed_base()
    if key_of:
        ours = {key_of(row) for row in items}
        for base in base_rows:
            key = key_of(base)
            if key in ours:
                continue
            row = {field: base.get(field) for field in REFERENCE_KEYS if base.get(field)}
            row.update({"key": key, "hidden": 1, "added": 0, "child": int(base.get("child") or 0)})
            items.append(row)

    existing = frappe.db.get_value("Custom Sidebar", {"module": MODULE, "user": ["is", "not set"]}, "name")
    if existing:
        sidebar = frappe.get_doc("Custom Sidebar", existing)
        sidebar.set("sidebar_items", [])
    else:
        sidebar = frappe.get_doc({"doctype": "Custom Sidebar", "module": MODULE})
    sidebar.label = definition.get("title") or MODULE
    sidebar.header_icon = definition.get("header_icon") or "accounting"
    for row in items:
        sidebar.append("sidebar_items", row)
    sidebar.save(ignore_permissions=True) if existing else sidebar.insert(ignore_permissions=True)
