"""Point of Sale for tenants: ERPNext's item queries, with the Company rule applied.

ERPNext's Point of Sale reads items with raw query-builder SQL, which skips the permission hooks that keep a
tenant to its own items. The two wrappers below (registered through ``override_whitelisted_methods``) call
ERPNext's own functions and drop any item that is not the tenant's. Everything else the screen calls reads through
permission-checked lists, and ``pos_profile`` is checked by the Desk guard (``SCOPED_PARAMETERS``).
"""

from __future__ import annotations

import frappe
from reckon_saas_platform.tenant_security import user_can_bypass_tenant

from reckon_accounts_saas.constants import MASTER_COMPANY_FIELD

MAX_PAGES = 25


def _erp():
    from erpnext.selling.page.point_of_sale import point_of_sale

    return point_of_sale


def owned_items(rows: list[dict], company: str | None, owners: dict[str, str | None] | None = None) -> list[dict]:
    """The rows whose item is the company's own. ``owners`` maps item code to owning company (looked up if absent)."""
    if company is None:
        return list(rows)
    codes = {row.get("item_code") for row in rows if row.get("item_code")}
    if owners is None:
        owners = {}
        if codes and frappe.db.has_column("Item", MASTER_COMPANY_FIELD):
            for name, owner in frappe.db.get_all("Item", filters={"name": ["in", list(codes)]}, fields=["name", MASTER_COMPANY_FIELD], as_list=True):
                owners[name] = owner
    return [row for row in rows if owners.get(row.get("item_code")) == company]


def _tenant_company() -> str | None:
    from reckon_accounts_saas.tenant import tenant_company

    return None if user_can_bypass_tenant() else tenant_company()


@frappe.whitelist()
def get_items(start, page_length, price_list, item_group, pos_profile, search_term=""):
    company = _tenant_company()
    if company is None:
        return _erp().get_items(start, page_length, price_list, item_group, pos_profile, search_term)
    start, wanted = int(start or 0), int(page_length or 40)
    found: list[dict] = []
    # Other tenants' items share the alphabetical list, so read on until this page is full (bounded).
    for _page in range(MAX_PAGES):
        result = _erp().get_items(start, wanted, price_list, item_group, pos_profile, search_term) or {}
        rows = result.get("items") if isinstance(result, dict) else result
        if not rows:
            break
        found += owned_items(rows, company)
        start += wanted
        if len(found) >= wanted or len(rows) < wanted:
            break
    return {"items": found[:wanted]}


@frappe.whitelist()
def search_for_serial_or_batch_or_barcode_number(search_value: str):
    result = _erp().search_for_serial_or_batch_or_barcode_number(search_value)
    company = _tenant_company()
    code = (result or {}).get("item_code") if isinstance(result, dict) else None
    if company is None or not code:
        return result
    return result if owned_items([{"item_code": code}], company) else {}
