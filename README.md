# DSA Loan Management

Frappe v16 app for a loan Direct Selling Agent (DSA) business: multi-entity / franchise organisation, CRM-driven lead-to-loan processing, credit & risk, **independent multi-lender submissions**, sanction → agreement → tranche disbursement, configurable commissions, and ERPNext-based accounting.

**Requires** Frappe v16, ERPNext v16, Frappe CRM v16, Python >= 3.14 (unchanged from the original project).

> **Status: not production-ready.** The code is statically validated and its pure business logic is unit-tested, but **nothing has been executed on a live Frappe/ERPNext/CRM site yet**. Read `docs/KNOWN_ISSUES.md` and run the runtime test suites (`docs/TESTING.md`) on a disposable site before any real use.

## Documents
| File | Purpose |
|---|---|
| `docs/INSTALL_AND_MIGRATE.md` | fresh install, upgrade, verification, backup/restore |
| `docs/ARCHITECTURE.md` | model, multi-lender design, accounting boundaries |
| `docs/ROLES_PERMISSIONS.md` | roles, data reach, sensitive fields |
| `docs/WORKFLOWS.md` | lifecycle, aggregation policy, commission & settlement flows |
| `docs/INTEGRATIONS.md` | CRM, ERPNext, bureau & lender provider interfaces |
| `docs/TESTING.md` | what ran, what did not, commands |
| `docs/IMPLEMENTATION_REPORT.md` | requirement-by-requirement status |
| `docs/CHANGE_REPORT.md` | what changed in this correction pass |
| `docs/KNOWN_ISSUES.md` | limitations, external dependencies, open policy questions |

## Developer tools
`python scripts/validate_app.py` (static cross-checks), `python scripts/generate_doctypes.py` (regenerates new DocType JSON), `python -m unittest dsa_loan_management.tests.test_finance dsa_loan_management.tests.test_logic_v2` (pure logic).

License: MIT
