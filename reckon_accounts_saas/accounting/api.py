"""Permission-checked entry points for the ReckonBooks accounting pages and reports.

These came across with the accounting engine from the ``reckon_accounts`` app, which
ReckonBooks' rail used to link into. The rail named four of that app's pages and reports
while nothing declared the dependency, so on a site without it the links were dropped and
``/desk/voucher-entry`` answered "Page not found". Carrying the engine here ends that: the
rail links only to things this app ships.

Only what the ported pages and reports actually call lives here. The rest of the original
``reckon_accounts.api`` - CSV export, filter metadata, link search, the direct voucher
writers - stayed behind, because nothing ReckonBooks ships reaches for it. The app's own
``reckon_accounts_saas.api`` is a different module and is untouched.
"""

import json
from collections.abc import Mapping

import frappe

from reckon_accounts_saas.accounting.adapters import get_gateway
from reckon_accounts_saas.accounting.dashboard import build_dashboard
from reckon_accounts_saas.accounting.voucher_entry_dashboard import build_voucher_entry_dashboard

# Filter keys whose empty string means "not set". Frappe's Link controls serialize a cleared
# field as "", which the engine's strict contract rejects.
LINK_FILTERS = frozenset(
    {
        "account",
        "cost_center",
        "project",
        "party_type",
        "party",
        "voucher_type",
        "voucher_no",
        "payment_type",
        "mode_of_payment",
        "reference_no",
        "fiscal_year",
        "finance_book",
        "customer_group",
        "supplier_group",
        "territory",
        "group_by",
        "current_assets_group",
        "current_liabilities_group",
    }
)

# Check controls arrive as 0/1 and the engine wants real booleans.
CHECK_FILTERS = ("only_entries_without_party", "include_default_book_entries", "show_opening_entries")


def normalize_report_filters(values):
    """Translate Frappe control serialization into the strict internal contract."""
    if isinstance(values, str):
        values = json.loads(values)
    if not isinstance(values, Mapping):
        raise ValueError("Report filters must be an object")

    result = dict(values)
    for key in LINK_FILTERS:
        if result.get(key) == "":
            result[key] = None
    for key in CHECK_FILTERS:
        if key in result and type(result[key]) is int and result[key] in (0, 1):
            result[key] = bool(result[key])

    if result.get("dimensions") == "":
        result["dimensions"] = {}
    elif isinstance(result.get("dimensions"), str):
        result["dimensions"] = json.loads(result["dimensions"])
    return result


@frappe.whitelist()
def dashboard_data(company, from_date, to_date):
    """Return the live Accounts Dashboard for one authorized company period."""
    try:
        return build_dashboard(
            get_gateway(),
            {
                "company": company,
                "from_date": from_date,
                "to_date": to_date,
                "page": 1,
                "page_size": 500,
            },
        )
    except ValueError as exc:
        frappe.throw(str(exc))


@frappe.whitelist()
def voucher_entry_data(company, from_date, to_date):
    """Return permission-aware voucher activity and entry analytics."""
    try:
        return build_voucher_entry_dashboard(
            frappe,
            {"company": company, "from_date": from_date, "to_date": to_date},
        )
    except ValueError as exc:
        frappe.throw(str(exc))
