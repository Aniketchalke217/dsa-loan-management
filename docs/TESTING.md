# Testing - what was and was not executed
## EXECUTED in the build sandbox (Python 3.12, no Frappe)
```bash
python3 scripts/validate_app.py        # DocType JSON, links, child tables, fetch_from, hook targets, JS->API, field-name checks,
                                       # controller self.<field> and child-row attribute checks   -> PASSED
python3 -m unittest dsa_loan_management.tests.test_finance dsa_loan_management.tests.test_logic_v2   # 21 pure-logic tests -> PASSED
python3 -m compileall -q dsa_loan_management scripts ; node --check on every .js                    # PASSED
```
Python 3.14 (the project's target) was not available; syntax was checked with 3.12.

## WRITTEN but NOT executed (need a disposable Frappe v16 + ERPNext v16 + CRM v16 site)
```bash
bench --site <test-site> set-config allow_tests true
bench --site <test-site> run-tests --app dsa_loan_management
# or by module:
bench --site <test-site> run-tests --module dsa_loan_management.tests.test_multi_lender
bench --site <test-site> run-tests --module dsa_loan_management.tests.test_security_runtime
bench --site <test-site> run-tests --module dsa_loan_management.tests.test_commission_accounting
bench --site <test-site> run-tests --module dsa_loan_management.tests.test_org_customers_automation
bench --site <test-site> run-tests --module dsa_loan_management.tests.test_lifecycle
```
| Area | Module |
|---|---|
| business models, hierarchy, reassignment, customer identity, automation, idempotent setup | `test_org_customers_automation` |
| mixed lender outcomes, two sanctions/disbursements, tranche rules, lender-specific documents, reuse without shared verification, resubmission, maker-checker, branch/scheme validation | `test_multi_lender` |
| per-role isolation, assigned-only, System Manager, sensitive child fields via real reads, bureau denial, API authorisation, private files, reports | `test_security_runtime` |
| rule selection, slabs, snapshots, centralized/direct, shares, adjustments, batch invoice, receipts (partial/short/excess), clawback, franchise settlement, TDS, cancellation guards, multi-company | `test_commission_accounting` (accounting parts SKIP until DSA Settings is configured) |
| original organisation tests | `dsa/doctype/*/test_*.py` (unchanged logic) |
**Do not treat any of these as passing until you have run them.** Gaps: scheduler end-to-end timing, dashboards/workspace rendering in the browser, GST on real tax templates, Journal Entry employee payouts, load/performance tests.
