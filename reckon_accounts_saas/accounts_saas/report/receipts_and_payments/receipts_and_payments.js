{% include "reckon_accounts_saas/public/js/report_filters.js" %}
frappe.query_reports["Receipts and Payments"] = reckon_accounts_saas.report_settings("Receipts and Payments");
