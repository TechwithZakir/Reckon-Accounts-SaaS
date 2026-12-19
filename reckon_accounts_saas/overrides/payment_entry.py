"""Payment Entry controller registered through ``override_doctype_class``.

Frappe keeps one controller class per doctype, so ReckonBooks' Payment Entry
behaviour lives here as a mixin. The mixin is inert unless its own fields are set
on the document and otherwise defers to ERPNext through ``super()``.

Office Expense moved here from ``reckon_accounts`` so ReckonBooks no longer
depends on that app.
"""

from __future__ import annotations

from erpnext.accounts.doctype.payment_entry.payment_entry import PaymentEntry as ERPNextPaymentEntry

from reckon_accounts_saas.overrides.office_expense_payment import OfficeExpensePaymentMixin


class PaymentEntry(OfficeExpensePaymentMixin, ERPNextPaymentEntry):
    """ERPNext Payment Entry with Office Expense payments."""
