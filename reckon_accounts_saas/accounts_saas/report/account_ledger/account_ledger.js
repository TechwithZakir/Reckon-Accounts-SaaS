{% include "reckon_accounts_saas/public/js/report_filters.js" %}
frappe.query_reports["Account Ledger"] = reckon_accounts_saas.report_settings("Account Ledger");
