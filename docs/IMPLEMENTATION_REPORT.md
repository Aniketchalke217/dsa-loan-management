# Implementation Report
Classes: **A** Completed and runtime-tested (executed on a live Frappe site) - *none*; **B** Implemented but not runtime-tested; **C** Partially implemented; **D** Blocked by external dependency; **E** Not implemented.
"Logic unit-tested" = pure functions executed outside Frappe (21 tests passed).

| # | Requirement | Class | Notes / evidence |
|---|---|---|---|
| 1 | Preserve org foundation (Entity/Unit/Membership, original roles & tests) | B | extended additively; original tests moved to a compat base class; static check passed |
| 2 | Three business models, origin vs current ownership, immutable attribution | B | unit validation, `set_only_once` + server guard; runtime tests written |
| 3 | Customer duplicate prevention across creation paths | B | DB-unique `DSA Customer Identity` + Customer/Contact hooks; tests written |
| 4 | Multi-lender architecture (own docs/queries/sanction/agreement/disbursements) | B | submission fields incl. branch/scheme/external ref/requested amount; relationship validation |
| 5 | Parent status derived by clear policy; mixed outcomes | B | `aggregate.py` (logic unit-tested); DB wrapper untested |
| 6 | Lender-specific checklists, reuse w/o shared verification, resubmission, maker-checker, effective rules | B | `DSA Lender Submission Document`, `checklist.py`; runtime tests written |
| 7 | Credit & risk (consent, report, risk, internal approval separate) | B | bureau interface only; **real bureau: D**; scoring logic unit-tested |
| 8 | Sanction / agreement / tranche disbursement rules, reconciliation, cancellation | B | unique tranche key, no over-disbursement, verified agreement |
| 9 | Commission calculation: rules, slabs, snapshots, one per disbursement, centralized/direct | B | rule selection / slab / maths unit-tested |
| 10 | Commission Invoice batching + approval -> Sales Invoice | B | |
| 11 | Lender Payout Statement line reconciliation -> Payment Entry (partial, TDS, short/excess, dispute) | B | write-off / excess surplus posting not implemented (E) |
| 12 | Clawback (lender vs franchise amounts, approval, credit note) | B | |
| 13 | Franchise Settlement (deductions, approval, PI, partial PE, outstanding) | B | |
| 14 | TDS / GST configurable | C | TDS via ERPNext categories; GST derived from templates; policy confirmation required |
| 15 | Commission ledger: operational, append-only, reconciles with ERPNext | B | reconciliation report; no GL posting |
| 16 | Accounting cancellation/idempotency/multi-company | B | voucher guards, row locks, company validation; DSA Override collection: E |
| 17 | Permissions (reach, fields, files, APIs, reports, System Manager) | B | runtime tests written |
| 18 | Automation: scoped notifications, dedup reminders, bounded retries, assignment | B | email/SMS: D/E |
| 19 | Reports & dashboards (pipeline, lender submissions, documents, disbursements, performance, commission, reconciliation, settlements) | B | explicit truncation messages; workspace unseen |
| 20 | Install/migration (idempotent setup, patches) | B | not run on a site |
| 21 | Test suites | C | 21 executed (pure); 81 new runtime tests written (plus 43 original organisation tests), **not executed** |
| 22 | Documentation | B | this set |
