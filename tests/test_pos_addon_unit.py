"""ReckonBooks POS add-on: module registration, reach and the item filter (no database)."""

from __future__ import annotations

import unittest

from frappe_stub import _Dict, app_modules


class PosModuleTests(unittest.TestCase):
    def test_pos_is_an_addon_that_follows_the_books(self):
        with app_modules("saas_module", "constants") as (_ctx, (module, c)):
            definition = module.get_pos_module_definition()
        self.assertEqual(definition["key"], "pos")
        self.assertEqual(definition["follows"], "accounts")
        self.assertEqual(definition["requires"], ["accounts"])
        self.assertIn("point-of-sale", definition["desk_pages"])
        self.assertTrue(set(c.POS_COMPANY_DOCTYPES) <= set(definition["desk_doctypes"]))
        self.assertEqual(definition["roles"], [])

    def test_books_alone_does_not_reach_pos(self):
        with app_modules("constants") as (_ctx, (c,)):
            self.assertNotIn("point-of-sale", c.ALLOWED_PAGES)
            self.assertFalse(set(c.POS_COMPANY_DOCTYPES) & set(c.ALLOWED_DOCTYPES))
            self.assertIn("POS Profile", c.ALL_COMPANY_DOCTYPES)
            self.assertEqual(c.SCOPED_PARAMETERS["pos_profile"], "POS Profile")

    def test_company_with_the_addon_reaches_the_till(self):
        with app_modules("desk_guard") as (ctx, (guard,)):
            ctx.saas.get_company_module_keys.return_value = ["accounts", "pos"]
            ctx.module_registry.get_saas_modules.return_value = [
                _Dict(key="pos", desk_pages=["point-of-sale"], desk_doctypes=["POS Profile", "POS Opening Entry"]),
            ]
            scope = guard.get_accounts_scope("owner@acme.example")
            without = None
            ctx.saas.get_company_module_keys.return_value = ["accounts"]
            without = guard.get_accounts_scope("owner@acme.example")
        self.assertIn("point-of-sale", scope.pages)
        self.assertIn("pos-profile", scope.routes)
        self.assertNotIn("point-of-sale", without.pages)
        self.assertNotIn("POS Profile", without.doctypes)


class OwnedItemsTests(unittest.TestCase):
    def test_only_the_companys_items_remain(self):
        with app_modules("pos") as (_ctx, (pos,)):
            rows = [{"item_code": "Mine"}, {"item_code": "Theirs"}, {"item_code": "Shared"}]
            owners = {"Mine": "Acme", "Theirs": "Other", "Shared": None}
            self.assertEqual(pos.owned_items(rows, "Acme", owners), [{"item_code": "Mine"}])

    def test_platform_staff_see_everything(self):
        with app_modules("pos") as (_ctx, (pos,)):
            rows = [{"item_code": "A"}, {"item_code": "B"}]
            self.assertEqual(pos.owned_items(rows, None), rows)


if __name__ == "__main__":
    unittest.main()
