# Known Issues, Limitations, External Dependencies, Open Policy Questions
## Verification status
1. **No runtime execution.** Nothing has run on a live Frappe v16 / ERPNext v16 / CRM v16 site. Expect first-run corrections (DocType sync, field names, ERPNext function signatures). Production readiness is **not** claimed.
2. Python 3.14 not available in the build sandbox; code checked on 3.12 only.
3. ERPNext calls (`get_payment_entry`, `make_return_doc`, Purchase Invoice `apply_tds`, `set_taxes`, Journal Entry) follow documented v16 behaviour but are unexecuted. Voucher guards rely on `before_cancel` hooks.
4. Dashboards/workspace/number cards are created programmatically and unseen in the UI.
5. CRM v16 field names are assumed (INTEGRATIONS.md).

## Functional limitations
6. Parent-application status is a derived read-model; staff cannot set it directly (by design). Split financing across lenders is allowed; over-sanction vs requested amount only warns.
7. DSA Override (Direct arrangement) shares are accrued and visible but **no collection/settlement document exists** for money owed by a franchise to the DSA; settle in ERPNext manually.
8. Lender statement: excess payments are flagged and only the outstanding is applied (the surplus needs an unallocated Payment Entry made manually); write-offs/short-payment write-off journals are not posted; commission invoices with receipts must be reversed through the statement, not the batch.
9. Receivable adjustments are blocked after a Sales Invoice exists (use clawback / credit note).
10. Employee payouts are a simple Journal Entry (expense / bank); no employee TDS (payroll should handle it). Agent TDS only via Tax Withholding Category.
11. GST: rate derived from the company template (percentage rows); no HSN / place-of-supply logic. ERPNext's invoice total may differ by rounding from the accrual; the invoice total then replaces the accrued amount at invoicing.
12. Customer duplicate rule: one mobile / email / PAN = one customer system-wide. A Customer created with no identifier cannot be checked. Shared family mobiles will be blocked (policy question below).
13. Reminders are in-app only; email/SMS needs outgoing-email/SMS configuration and is not implemented. No customer-facing notifications.
14. Legacy roles keep global org-structure visibility (compat). Administrator is a superuser.
15. Real bureau / lender API integrations: interface only; need contracts and credentials.
16. Reports truncate only with an explicit on-screen message (5,000-row cap on list reports; aggregate reports are unlimited); no server-side pagination UI.
17. No load/performance testing; indexes exist on key link/status fields only.

## Business-policy decisions needing confirmation
* One identity = one customer across franchises? (Currently yes, cross-org duplicates blocked.)
* Are franchise shares payable only in proportion to lender receipts? (Setting `payout_requires_receipt`, default on.)
* Who approves commission batches / settlements / clawbacks (currently Accounts Manager, DSA Admin, DSA Owner; preparer can never approve)?
* Should Sales Invoices be auto-submitted after approval (default: draft for Accounts review)?
* Lender TDS and payout TDS rates/thresholds, GST applicability for franchise and agent payouts - to be set by your accountant in ERPNext categories/templates; the app invents none.
* Treatment of excess lender payments and short-payment write-offs.
* Whether several lenders may be accepted simultaneously for one application (currently allowed).
* Document rule effective-dating: rules with no dates are always effective.
* Retention/archival of private documents.

## Migration notes
Unused column `accepted_bank_link` remains in the database. First `migrate` on an existing site should be rehearsed on a restored copy; patches log (Error Log) rather than abort when legacy data conflicts.
