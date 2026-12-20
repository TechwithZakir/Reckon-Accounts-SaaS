from reckon_accounts_saas.accounting.reporting import execute_report


def execute(filters=None):
    return execute_report("General Ledger Custom", filters)
