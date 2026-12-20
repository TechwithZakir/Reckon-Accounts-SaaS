"""ReckonBooks ships everything its rail names, so it needs no second app installed.

The rail linked to four pages and reports that lived in ``reckon_accounts`` while nothing
declared that app as a dependency. On a site without it the sidebar builder dropped those
links and ``/desk/voucher-entry`` answered "Page not found". The accounting engine, the two
pages and the two reports now live here, and these tests keep it that way.
"""

from __future__ import annotations

import ast
import json
import unittest
from pathlib import Path

from frappe_stub import REPO_ROOT

APP = Path(REPO_ROOT) / "reckon_accounts_saas"
SIDEBAR = APP / "workspace_sidebar" / "accounts_saas.json"
PORTED_PAGES = ("voucher_entry", "accounts_dashboard")
PORTED_REPORTS = ("cash_book", "party_ledger")


def shipped_reports():
    """Report names this app ships, read from the report files themselves."""
    return {
        json.loads(open(j, encoding="utf-8").read())["name"]
        for j in (APP / "accounts_saas" / "report").rglob("*.json")
    }


def expected_reports():
    """The names constants.py already promised, long before any of them shipped."""
    tree = ast.parse(open(APP / "constants.py", encoding="utf-8").read())
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and any(
            getattr(t, "id", None) == "RECKON_ACCOUNTS_REPORTS" for t in node.targets
        ):
            return {e.value for e in node.value.elts}
    raise AssertionError("RECKON_ACCOUNTS_REPORTS is gone from constants.py")
# ERPNext ships this one; the rail links to it without this app owning it.
FOREIGN_PAGES = {"point-of-sale"}


def role_constants():
    """The role names constants.py defines, read as literals so no import is needed."""
    tree = ast.parse(open(APP / "constants.py", encoding="utf-8").read())
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value.startswith("Reckon "):
            found.add(node.value)
    return found


def app_module_references(path):
    """Module paths this file really uses. Parsed, so prose in a docstring does not count."""
    tree = ast.parse(open(path, encoding="utf-8").read())
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
        elif isinstance(node, ast.Name):
            names.add(node.id)
    return names


def sidebar_items():
    return json.loads(open(SIDEBAR, encoding="utf-8").read())["items"]


def links():
    return [i for i in sidebar_items() if i.get("type") == "Link"]


class PortedAssetsTests(unittest.TestCase):
    def test_every_page_and_report_the_rail_names_is_shipped_here(self):
        """A link to something no installed app provides is silently dropped from the rail,
        which is how the Voucher Entry 404 stayed hidden until someone typed the URL."""
        own_pages = {
            json.loads(open(j, encoding="utf-8").read())["name"]
            for j in (APP / "accounts_saas" / "page").rglob("*.json")
        }
        own_reports = {
            json.loads(open(j, encoding="utf-8").read())["name"]
            for j in (APP / "accounts_saas" / "report").rglob("*.json")
        }
        for link in links():
            if link["link_type"] == "Page" and link["link_to"] not in FOREIGN_PAGES:
                self.assertIn(link["link_to"], own_pages, link["label"])
            elif link["link_type"] == "Report" and link["link_to"] in expected_reports():
                self.assertIn(link["link_to"], own_reports, link["label"])

    def test_every_report_the_app_promises_is_shipped(self):
        """constants.py named 25 reports as this app's own while it shipped none of them, so
        the Accounts Dashboard asked for General Ledger Custom and got "Report not found"."""
        self.assertEqual(sorted(expected_reports() - shipped_reports()), [])

    def test_the_ported_files_are_all_present(self):
        for page in PORTED_PAGES:
            folder = APP / "accounts_saas" / "page" / page
            for ext in ("js", "css", "json"):
                self.assertTrue((folder / f"{page}.{ext}").is_file(), f"{page}.{ext}")
        for report in PORTED_REPORTS:
            folder = APP / "accounts_saas" / "report" / report
            for ext in ("py", "json"):
                self.assertTrue((folder / f"{report}.{ext}").is_file(), f"{report}.{ext}")
        self.assertTrue((APP / "accounting" / "api.py").is_file())

    def test_the_ported_metadata_claims_this_apps_module(self):
        """Module decides which app owns it, and so whether migrate keeps or sweeps it."""
        for page in PORTED_PAGES:
            doc = json.loads(open(APP / "accounts_saas" / "page" / page / f"{page}.json", encoding="utf-8").read())
            self.assertEqual(doc["module"], "Accounts SaaS", page)
            self.assertEqual(doc["standard"], "Yes", page)
        for report in PORTED_REPORTS:
            doc = json.loads(open(APP / "accounts_saas" / "report" / report / f"{report}.json", encoding="utf-8").read())
            self.assertEqual(doc["module"], "Accounts SaaS", report)
            self.assertEqual(doc["ref_doctype"], "GL Entry", report)

    def test_the_ported_metadata_only_names_roles_this_app_ships(self):
        """The original named reckon_accounts' roles, which do not exist on a site without it,
        so every one of these pages would have been visible to nobody."""
        # Vendor Superuser comes from the platform app, System Manager from Frappe.
        allowed = role_constants() | {"Reckon Vendor Superuser", "System Manager"}
        for folder, names in (("page", PORTED_PAGES), ("report", PORTED_REPORTS)):
            for name in names:
                doc = json.loads(open(APP / "accounts_saas" / folder / name / f"{name}.json", encoding="utf-8").read())
                for row in doc["roles"]:
                    self.assertIn(row["role"], allowed, f"{name}: {row['role']}")


class NoDependencyOnTheOldAppTests(unittest.TestCase):
    def test_no_python_in_this_app_imports_reckon_accounts(self):
        """The point of the port. One missed import and a site without that app breaks again."""
        offenders = []
        for path in APP.rglob("*.py"):
            if "__pycache__" in path.parts:
                continue
            for ref in app_module_references(path):
                if ref == "reckon_accounts" or ref.startswith("reckon_accounts."):
                    offenders.append((path.relative_to(REPO_ROOT).as_posix(), ref))
        self.assertEqual(offenders, [])

    def test_no_client_asset_calls_the_old_apps_endpoints(self):
        offenders = []
        assets = list((APP / "accounts_saas").rglob("*.js")) + list((APP / "public").rglob("*.js"))
        for path in assets:
            text = open(path, encoding="utf-8").read()
            if "reckon_accounts." in text.replace("reckon_accounts_saas.", ""):
                offenders.append(path.name)
        self.assertEqual(offenders, [])

    def test_the_reports_call_the_engine_that_ships_here(self):
        for report in PORTED_REPORTS:
            text = open(APP / "accounts_saas" / "report" / report / f"{report}.py", encoding="utf-8").read()
            self.assertIn("reckon_accounts_saas.accounting", text, report)


class RailShapeTests(unittest.TestCase):
    def test_no_target_appears_twice(self):
        """Voucher Entry sat both at the top and inside Money; the reference rail has it once."""
        targets = [i["link_to"] for i in links()]
        self.assertEqual(sorted({t for t in targets if targets.count(t) > 1}), [])

    def test_the_rail_still_covers_every_section(self):
        headings = [i.get("label") for i in sidebar_items() if i.get("type") == "Section Break"]
        self.assertEqual(headings, ["Sales", "Purchase", "Money", "Stock", "Reports", "Setup"])


if __name__ == "__main__":
    unittest.main()
