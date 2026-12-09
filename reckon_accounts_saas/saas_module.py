from __future__ import annotations

from reckon_accounts_saas.constants import (
    ADMIN_ROLE,
    ALLOWED_DOCTYPES,
    ALLOWED_PAGES,
    ALLOWED_REPORTS,
    HOME_PAGE,
    HOME_ROUTE,
    MODULE_KEY,
    POS_CHILD_DOCTYPES,
    POS_COMPANY_DOCTYPES,
    POS_MODULE_KEY,
    POS_PAGES,
    POS_READ_ONLY_GLOBALS,
    READ_ONLY_GLOBALS,
    SAAS_ROLES,
)


def get_module_definition() -> dict:
    """Registration with Reckon SaaS Platform (``reckon_saas_modules`` hook)."""
    return {
        "key": MODULE_KEY,
        "label": "ReckonBooks",
        "description": "Complete Accounting, Sales, Purchase, Inventory & Stock management software for your business. Invoices, bills, payments, inventory and "
        "Tally-style books in Bangla and English.",
        "workspace": f"app/{HOME_PAGE}",
        "home_route": HOME_ROUTE,
        "admin_role": ADMIN_ROLE,
        "roles": list(SAAS_ROLES),
        "seed_handler": "reckon_accounts_saas.seed.run_accounts_seed",
        "subscription_features": [
            "sales_invoices_and_quotations",
            "purchase_bills_and_orders",
            "stock_and_warehouses",
            "cash_bank_and_payments",
            "tally_style_books_and_reports",
            "team_roles_for_sales_purchase_stock",
        ],
        "desk_pages": sorted(ALLOWED_PAGES),
        "desk_doctypes": sorted(ALLOWED_DOCTYPES),
        # Read-only for tenants (has_read_only_global_permission): vendor-wide lists and settings.
        "desk_reference_doctypes": sorted(READ_ONLY_GLOBALS),
        "desk_reports": sorted(ALLOWED_REPORTS),
    }


def get_pos_module_definition() -> dict:
    """ReckonBooks POS, a paid add-on a company buys on top of ReckonBooks (``follows`` the accounts module).

    It has its own SaaS Plan and price. Anyone who was given ReckonBooks has it once the company holds the add-on,
    so it adds no team-page tick of its own, no roles and no landing page: it only opens ERPNext's Point of Sale
    and the documents behind it, scoped to the company like the rest of the books.
    """
    return {
        "key": POS_MODULE_KEY,
        "label": "ReckonBooks POS",
        "description": "Point of Sale for your shop or counter: fast billing, cash and card payments, opening and closing "
        "of the till, receipts and stock that updates as you sell. An add-on to ReckonBooks.",
        "addon_of": MODULE_KEY,
        "follows": MODULE_KEY,
        "requires": [MODULE_KEY],
        "workspace": f"app/{HOME_PAGE}",
        "home_route": HOME_ROUTE,
        "admin_role": ADMIN_ROLE,
        "roles": [],
        "subscription_features": [
            "point_of_sale_counter_billing",
            "cash_and_card_payments",
            "till_opening_and_closing",
            "pos_receipts",
        ],
        "desk_pages": sorted(POS_PAGES),
        "desk_doctypes": sorted(POS_COMPANY_DOCTYPES + POS_CHILD_DOCTYPES + POS_READ_ONLY_GLOBALS),
        "desk_reference_doctypes": sorted(POS_READ_ONLY_GLOBALS),
        "desk_reports": [],
    }
