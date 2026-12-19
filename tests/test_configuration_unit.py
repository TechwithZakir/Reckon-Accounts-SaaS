"""Hooks, module definition, navigation and lean-form configuration stay consistent."""

from __future__ import annotations

import json
import unittest
from pathlib import Path
from types import SimpleNamespace

from frappe_stub import REPO_ROOT, app_modules

APP = REPO_ROOT / "reckon_accounts_saas"


class HooksTests(unittest.TestCase):
    def test_purchase_and_sales_forms_can_read_the_buying_and_selling_settings(self):
        # Purchase and sales forms load these on open; without them a tenant saw "Buying Settings is not available".
        with app_modules("hooks", "constants") as (_ctx, (hooks, c)):
            for doctype in ("Buying Settings", "Selling Settings"):
                with self.subTest(doctype=doctype):
                    self.assertIn(doctype, c.ALLOWED_DOCTYPES)
                    self.assertIn(doctype, c.LOOKUP_ONLY_DOCTYPES)  # reachable by the API, not as a Desk page
                    self.assertIn(doctype, c.READ_ONLY_GLOBALS)  # tenants read them; only vendor staff change them
                    self.assertIn(doctype, hooks.has_permission)

    def test_every_isolated_doctype_has_query_permission_and_save_hooks(self):
        with app_modules("hooks", "constants") as (_ctx, (hooks, c)):
            for doctype in c.COMPANY_DOCTYPES + c.OWNED_MASTERS + c.SHARED_OR_OWNED_MASTERS:
                with self.subTest(doctype=doctype):
                    self.assertIn(doctype, hooks.permission_query_conditions)
                    self.assertIn(doctype, hooks.has_permission)
                    self.assertIn("before_validate", hooks.doc_events[doctype]) if doctype not in {
                        "GL Entry", "Stock Ledger Entry", "Payment Ledger Entry"} else None
            for doctype in ("Company", "Bin", "User"):
                self.assertIn(doctype, hooks.permission_query_conditions)

    def test_hook_paths_resolve_to_functions(self):
        with app_modules("hooks", "tenant", "desk_guard", "access", "simple_forms", "install", "api", "seed") as (_ctx, mods):
            hooks = mods[0]
            modules = {m.__name__: m for m in mods}
            paths = set(hooks.permission_query_conditions.values()) | set(hooks.has_permission.values())
            paths |= {p for events in hooks.doc_events.values() for p in events.values()}
            paths |= set(hooks.before_request) | set(hooks.after_request)
            paths |= {hooks.get_website_user_home_page, hooks.boot_session, hooks.after_install, hooks.after_migrate,
                      hooks.add_to_apps_screen[0]["has_permission"]}
            for path in sorted(paths):
                module_name, _, function = path.rpartition(".")
                with self.subTest(path=path):
                    self.assertTrue(callable(getattr(modules[module_name], function)))

    def test_hooks_expose_no_stray_public_names(self):
        with app_modules("hooks") as (_ctx, (hooks,)):
            known = {
                "app_name", "app_title", "app_publisher", "app_description", "app_email", "app_license",
                "app_logo_url", "app_icon_url", "app_icon_title", "app_icon_route", "required_apps",
                "add_to_apps_screen", "after_install", "after_migrate", "reckon_saas_modules", "before_request",
                "after_request", "get_website_user_home_page", "boot_session", "permission_query_conditions",
                "has_permission", "doc_events", "doctype_js", "fixtures", "app_include_js", "override_whitelisted_methods",
                "override_doctype_class",
            }
            public = {name for name in vars(hooks) if not name.startswith("_") and name != "annotations"}
            self.assertEqual(public - known, set())

    def test_requires_erpnext_and_the_platform_but_not_reckon_accounts(self):
        """Office Expense moved into this app, so reckon_accounts is no longer a dependency."""
        with app_modules("hooks") as (_ctx, (hooks,)):
            self.assertTrue({"erpnext", "reckon_saas_platform"} <= set(hooks.required_apps))
            self.assertNotIn("reckon_accounts", hooks.required_apps)


class ModuleDefinitionTests(unittest.TestCase):
    def test_definition_matches_platform_contract(self):
        with app_modules("saas_module", "constants") as (_ctx, (module, c)):
            definition = module.get_module_definition()
        self.assertEqual(definition["key"], "accounts")
        self.assertEqual(definition["admin_role"], "Reckon Accounts SaaS Admin")
        self.assertEqual(definition["seed_handler"], "reckon_accounts_saas.seed.run_accounts_seed")
        self.assertIn("accounts-home", definition["desk_pages"])
        self.assertIn("Sales Invoice", definition["desk_doctypes"])
        self.assertIn("Profit and Loss Statement", definition["desk_reports"])
        self.assertTrue(definition["description"])

    def test_every_profile_has_its_saas_role(self):
        with app_modules("constants") as (_ctx, (c,)):
            for profile, roles in c.PROFILE_ROLES.items():
                self.assertIn(roles[0], c.SAAS_ROLES, profile)
            self.assertNotIn("System Manager", c.MANAGED_ROLES)
            self.assertNotIn("Reckon Vendor Superuser", c.MANAGED_ROLES)

    def test_platform_assignment_offers_every_profile(self):
        platform = REPO_ROOT.parent / "Reckon SaaS Platform"
        path = platform / "reckon_saas_platform/saas_platform/doctype/tenant_user_assignment/tenant_user_assignment.json"
        if not path.exists():
            self.skipTest("platform checkout not next to this repository")
        options = next(f["options"] for f in json.loads(path.read_text(encoding="utf-8"))["fields"]
                       if f["fieldname"] == "role_profile").split("\n")
        with app_modules("constants") as (_ctx, (c,)):
            self.assertEqual(set(c.PROFILES) - set(options), set())


class NavigationTests(unittest.TestCase):
    def test_sidebar_only_points_at_reachable_things(self):
        with app_modules("install", "constants") as (ctx, (install, c)):
            ctx.frappe.db.exists.return_value = True
            sidebar = install.workspace_sidebar_doc()
        for item in sidebar["items"]:
            if item["type"] != "Link":
                continue
            with self.subTest(item=item["label"]):
                if item["link_type"] == "DocType":
                    self.assertIn(item["link_to"], c.ALLOWED_DOCTYPES)
                    self.assertNotIn(item["link_to"], c.LOOKUP_ONLY_DOCTYPES)
                elif item["link_type"] == "Report":
                    self.assertIn(item["link_to"], c.ALLOWED_REPORTS)
                else:
                    # Point of Sale is a page of the POS add-on module, not of ReckonBooks itself.
                    self.assertIn(item["link_to"], set(c.ALLOWED_PAGES) | set(c.POS_PAGES))
        self.assertEqual(sidebar["items"][0]["link_to"], "accounts-home")

    def test_pages_exist_with_matching_roles(self):
        for page, roles in (("accounts_home", "Reckon Accounts SaaS Sales User"), ("accounts_team", "Reckon Accounts SaaS Admin")):
            data = json.loads((APP / "accounts_saas/page" / page / f"{page}.json").read_text(encoding="utf-8"))
            self.assertEqual(data["module"], "Accounts SaaS")
            self.assertIn(roles, {r["role"] for r in data["roles"]})
            self.assertTrue((APP / "accounts_saas/page" / page / f"{page}.js").exists())

    def test_the_desk_loads_the_form_on_shim_before_anything_else(self):
        """ERPNext registers one handler for several events by passing frappe.ui.form.on a
        fourth argument. The API takes three, so an event name is stored as the handler and
        calling it throws out of the form's render: the Quotation form stays blank."""
        shim = APP / "public/js/form_on_compat.js"
        self.assertTrue(shim.exists())
        source = shim.read_text(encoding="utf-8")
        self.assertIn("arguments.length > 3", source)
        self.assertIn('typeof fn === "function"', source)

        hooks = (APP / "hooks.py").read_text(encoding="utf-8")
        includes = hooks[hooks.index("app_include_js"):hooks.index("add_to_apps_screen")]
        # it only helps if it runs before the doctype scripts, so it goes first
        self.assertLess(includes.index("form_on_compat.js"), includes.index("brand.js"))

    def test_migrate_creates_the_office_expense_link_field(self):
        """Without Payment Entry's rd_office_expense field the controller cannot tell an
        Office Expense payment from an ordinary one, so ERPNext rejects the party-less
        entry and nothing can be submitted. Fixture sync does not reliably create it."""
        source = (APP / "install.py").read_text(encoding="utf-8")
        self.assertIn("def ensure_office_expense_link_field()", source)
        after_migrate = source[source.index("def after_migrate()"):source.index("def setup_roles()")]
        self.assertIn("ensure_office_expense_link_field()", after_migrate)
        # and it must stay get-or-create, since it runs on every migrate
        body = source[source.index("def ensure_office_expense_link_field()"):]
        body = body[: body.index("def backfill_contact_owners()")]
        self.assertIn('frappe.db.exists("Custom Field"', body)

    def test_scripts_shared_with_other_apps_start_with_a_semicolon(self):
        """Frappe concatenates every app's doctype_js for a form into one script, and the
        file before ours may end without a semicolon - crm's quotation prefill ends in a
        closing paren. Nothing separates them, so opening with a parenthesis turns both
        files into a single call expression and the form never renders."""
        for name in ("simple_form.js",):
            with self.subTest(script=name):
                body = (APP / "public/js" / name).read_text(encoding="utf-8")
                code = [x for x in body.splitlines() if x.strip() and not x.strip().startswith("//")]
                self.assertTrue(code[0].startswith(";"), f"{name} must not open with a bare paren")

    def test_the_office_expense_form_does_not_chain_finally(self):
        """frappe.call hands back a jQuery promise, whose .then() has .always() but no
        .finally(); chaining one threw on every refresh of the form."""
        js = (APP / "accounts_saas/doctype/office_expense/office_expense.js").read_text(encoding="utf-8")
        self.assertNotIn(".finally(()", js)
        self.assertIn('typeof pending.always === "function"', js)

    def test_home_page_quick_links_are_reachable(self):
        js = (APP / "accounts_saas/page/accounts_home/accounts_home.js").read_text(encoding="utf-8")
        with app_modules("constants") as (_ctx, (c,)):
            for report in ("Day Book", "Cash Book", "Stock Balance", "Accounts Receivable", "Profit and Loss Statement"):
                self.assertIn(report, js)
                self.assertIn(report, c.ALLOWED_REPORTS)


class OfficeExpenseTests(unittest.TestCase):
    """Reckon Accounts' Office Expense is tenant-scoped and one click away."""

    def test_office_expense_documents_are_tenant_isolated(self):
        with app_modules("hooks", "constants") as (_ctx, (hooks, c)):
            for doctype in ("Office Expense", "Office Expense Settings"):
                with self.subTest(doctype=doctype):
                    self.assertIn(doctype, c.COMPANY_DOCTYPES)
                    self.assertEqual(
                        hooks.doc_events[doctype]["before_validate"],
                        "reckon_accounts_saas.tenant.bind_company_document",
                    )
                    self.assertIn(doctype, hooks.permission_query_conditions)
                    self.assertIn(doctype, hooks.has_permission)
            for child in ("Office Expense Item", "Office Expense Category Setup", "Office Expense Payment Setup"):
                self.assertIn(child, c.CHILD_DOCTYPES)
                self.assertIn(child, c.LOOKUP_ONLY_DOCTYPES)

    def test_left_menu_links_the_form_and_its_setup(self):
        with app_modules("install") as (ctx, (install,)):
            ctx.frappe.db.exists.return_value = True
            items = install.workspace_sidebar_doc()["items"]
        links = [(item["label"], item["link_to"]) for item in items if item["type"] == "Link"]
        self.assertIn(("Office Expenses", "Office Expense"), links)
        self.assertIn(("Office Expense Setup", "Office Expense Settings"), links)
        sections = [item["label"] for item in items if item["type"] != "Link"]
        money = links.index(("Payments", "Payment Entry"))
        self.assertLess(money, links.index(("Office Expenses", "Office Expense")))
        self.assertIn("Money", sections)

    def test_left_menu_hides_links_when_reckon_accounts_lacks_the_doctype(self):
        with app_modules("install") as (ctx, (install,)):
            ctx.frappe.db.exists.side_effect = lambda doctype, name=None: not str(name).startswith("Office Expense")
            items = install.workspace_sidebar_doc()["items"]
        self.assertFalse([item for item in items if str(item.get("link_to", "")).startswith("Office Expense")])

    def test_home_page_has_an_office_expense_action(self):
        js = (APP / "accounts_saas/page/accounts_home/accounts_home.js").read_text(encoding="utf-8")
        self.assertIn('frappe.new_doc("Office Expense")', js)


class LeanFormTests(unittest.TestCase):
    def test_lean_forms_cover_reachable_doctypes_only(self):
        with app_modules("form_config", "constants") as (_ctx, (forms, c)):
            for doctype, fields in forms.ESSENTIAL_FIELDS.items():
                with self.subTest(doctype=doctype):
                    self.assertIn(doctype, c.ALLOWED_DOCTYPES)
                    self.assertEqual(len(fields), len(set(fields)), "duplicate field")
            self.assertIn("company", forms.ALWAYS_HIDDEN)

    def test_boot_flags_tenants_only(self):
        with app_modules("simple_forms") as (ctx, (forms,)):
            boot = SimpleNamespace()
            forms.boot_session(boot)
            self.assertTrue(boot.reckon_simple_forms["enabled"])
            self.assertIn("Sales Invoice", boot.reckon_simple_forms["fields"])
            ctx.tenant_security.user_can_bypass_tenant.return_value = True
            boot = SimpleNamespace()
            forms.boot_session(boot)
            self.assertFalse(boot.reckon_simple_forms["enabled"])

    def test_form_script_registered_for_every_lean_doctype(self):
        with app_modules("hooks", "form_config") as (_ctx, (hooks, forms)):
            self.assertEqual(set(hooks.doctype_js), set(forms.ESSENTIAL_FIELDS))
        self.assertTrue(Path(APP / "public/js/simple_form.js").exists())


if __name__ == "__main__":
    unittest.main()


class SidebarOrderTests(unittest.TestCase):
    def test_accounts_dashboard_sits_right_after_home(self):
        data = json.loads((APP / "workspace_sidebar" / "accounts_saas.json").read_text(encoding="utf-8"))
        labels = [(item.get("link_to"), item.get("child")) for item in data["items"][:3]]
        self.assertEqual(labels[0][0], "accounts-home")
        self.assertEqual(labels[1], ("accounts-dashboard", 0))  # top level, not tucked under Reports
        self.assertEqual(sum(1 for item in data["items"] if item.get("link_to") == "accounts-dashboard"), 1)
        self.assertIn("move_accounts_dashboard_to_top", (APP / "patches.txt").read_text(encoding="utf-8"))


class HomeAndMenuTests(unittest.TestCase):
    def test_the_quick_voucher_entry_tile_follows_purchase_bill(self):
        js = (APP / "accounts_saas/page/accounts_home/accounts_home.js").read_text(encoding="utf-8")
        labels = [line.split('__("')[1].split('")')[0] for line in js.splitlines() if line.lstrip().startswith("{ label: __(")]
        self.assertEqual(labels[:3], ["Sales Invoice", "Purchase Bill", "Quick Voucher Entry"])
        self.assertNotIn("Expense / Income", js)
        self.assertIn('frappe.set_route("voucher-entry")', js)

    def test_a_voucher_entry_shortcut_sits_right_after_the_accounts_dashboard(self):
        data = json.loads((APP / "workspace_sidebar" / "accounts_saas.json").read_text(encoding="utf-8"))
        top = [(item.get("link_to"), item.get("child")) for item in data["items"][:3]]
        self.assertEqual(top, [("accounts-home", 0), ("accounts-dashboard", 0), ("voucher-entry", 0)])
        self.assertIn("add_voucher_entry_shortcut", (APP / "patches.txt").read_text(encoding="utf-8"))


class BrandTests(unittest.TestCase):
    def test_the_module_is_sold_as_reckonbooks(self):
        with app_modules("saas_module") as (_ctx, (module,)):
            definition = module.get_module_definition()
            self.assertEqual(definition["label"], "ReckonBooks")
            self.assertIn("Inventory & Stock management software for your business", definition["description"])
