# Change Report - correction and completion pass
## Confirmed defects corrected (from the review)
* Lender requirements were shared `DSA Loan Document` rows -> now independent per-submission requirement records.
* Parent application status was moved by individual events and a single "accepted" link -> derived from all submissions; `accepted_bank_link` removed.
* Single-lender assumptions in agreement / disbursement / sanction flows removed; totals are sums over submissions.
* Duplicate-customer protection relied on GET_LOCK and custom fields on one path -> DB-unique identity registry across paths.
* Franchise payouts and lender receipts shared one settlement type with per-commission invoices -> dedicated batch / statement / settlement / clawback documents; payout TDS implemented through ERPNext.
* Commission rule changes could not affect history only by convention -> immutable snapshots (rule JSON, slab, GST rate, share totals) enforced in validate.
* `mask()` returned short values unmasked; provider error text could persist PII; System Manager bypass applied to sensitive data; notifications went to every user with a role and repeated daily; assignment could choose managers/disabled users; reports silently truncated at default page size (performance report) -> all fixed.
* ERPNext vouchers could be cancelled directly, desynchronising DSA records -> guarded.
* Accounts, templates and cost centres were company-agnostic -> per-company configuration validated against the company.
* Installation guide formatting inconsistencies rewritten (I could not identify a specific typo; every command was re-written one app per line).
## Missing features implemented
DSA Lender Submission Document, Lender Branch, requirement effective-dating, Commission Rule Slab, Commission Adjustment (approved), Commission Invoice (+item), Lender Payout Statement (+item), Commission Clawback, Franchise Settlement (+item, payments), Company Accounting table, Customer Identity, Automation Log, new reports, patches, voucher guards.
## Security improvements
Sensitive-doctype System Manager denial, private-file check against File records, field-level fields extended to risk-assessment data, scoped recipients, role gates on whitelisted methods, maker-checker everywhere money moves.
## Accounting improvements
ERPNext as source of truth; no GL in app; idempotent creators; reconciliation report; cancellation via owning document; multi-company validation.
## Migration improvements
Four idempotent post_model_sync patches; setup never overwrites settings; unused column documented.
## Tests executed / not executed
Executed: static validator (3 layers), 21 pure-logic tests, compile + JS syntax. **Not executed:** all Frappe runtime tests.
## Remaining limitations
See KNOWN_ISSUES.md.
