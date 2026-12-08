# Architecture
## Layers
CRM (Lead -> Deal) -> ERPNext Customer -> **DSA Loan Application** -> lender submissions -> sanction / agreement / disbursement -> commission -> ERPNext accounting.
* **Frappe CRM**: leads, deals, sources. DSA adds `dsa_*` attribution custom fields.
* **ERPNext**: Customer, Contact, Employee, Company, Supplier, Sales/Purchase Invoice, Payment Entry, Journal Entry, GL - **the accounting source of truth**.
* **This app**: organisation, products, lenders, processing, operational commission tracking and references.

## Organisation (preserved + extended)
DSA Entity (DSA / Franchise) -> DSA Organizational Unit (parent_unit hierarchy; `business_owner`, `operating_entity`, derived `business_model`, `commission_arrangement`) -> DSA Unit Membership. Models: DSA owned & operated; DSA owned & franchise operated; franchise owned & operated (validated on the unit). Employee (ERPNext) != User (Frappe); `Employee.user_id` links them and reach derives from active memberships.

## Attribution never overwritten
Origin fields (`dsa_origin_*`, `dsa_lead_generating_*`) are stamped once (Lead -> Deal -> Application), `set_only_once`, and guarded server-side. Reassignment changes only current ownership fields and re-syncs child documents.

## Multi-lender design
```
Customer 1-* Loan Application 1-* Lender Submission (DSA Application Bank Link)
Lender Submission 1-* Lender Submission Document (its own checklist)   1-* Query (child)
Lender Submission 1-1 active Sanction -> 1-1 Agreement -> 1-* Disbursement tranches
```
A submission carries lender, lender product, scheme (via the product), lender branch (validated against the lender's branches), external lender application number, requested amount, submission date, queries, rejection reason, sanction/agreement links and disbursement status. Nothing about one submission is ever copied to another.

**Parent status = read-model.** `aggregate.derive_status` (policy in the module docstring and WORKFLOWS.md) derives the application status, `lender_summary`, `sanctioned_amount` (sum of *accepted* sanctions) and `disbursed_amount` (sum of all confirmed disbursements) from all submissions after every submission change.

## Lender-specific documents
* *DSA Loan Document* = application-level requirements (loan product rules) verified internally.
* *DSA Lender Submission Document* = one requirement record **per lender submission**, generated from that lender product's *effective, active* rules for each party (role / employment type). A physical file may be reused (copied from the application-level document), but status, verification, rejection, resubmission (`attempt_no`) and waiver are per requirement. Verification records target exactly one of the two kinds. Maker-checker: the uploader cannot verify.

## Credit and risk
Consent -> Bureau Request -> Bureau Report (manual or provider) -> Risk Assessment (submittable; FOIR, LTV, EMI, thresholds from settings) -> internal decision (Credit Manager). Internal approval is stored on the application and is distinct from lender sanction.

## Commission and accounting boundary
**Operational** (this app): Commission Rule (+slabs) -> **DSA Commission** (one per confirmed disbursement, DB-unique, immutable snapshot incl. rule JSON, slab, GST rate, shares by type, receiver, company, date) -> **DSA Commission Ledger** (append-only operational sub-ledger: Receivable/Payable accrual, settlement, TDS, adjustment, reversal; **never posts GL**; reconciled to ERPNext by the *DSA Commission Reconciliation* report).
**Accounting** (ERPNext): 
* *Commission Invoice batch* (one lender + one company; Accounts prepares, a different authorised user approves) -> **Sales Invoice** (draft by default).
* *Lender Payout Statement* (line-by-line vs commissions; expected / reported / TDS / difference / short / excess / dispute; original statement attached) -> **Payment Entry** per Sales Invoice (TDS as deduction to the company's TDS receivable account). Partial receipts supported by policy setting.
* *Clawback* (lender amount and franchise recovery are separate, separately approved) -> draft **Credit Note**; franchise recovery is deducted in the next settlement.
* *Franchise Settlement* (eligible shares - approved clawbacks - approved deductions) -> **Purchase Invoice** (TDS computed by ERPNext from the Tax Withholding Category) -> partial **Payment Entries**; outstanding comes from ERPNext.
* *Commission Settlement* (agents -> Purchase Invoice + Payment Entry; employees -> Journal Entry).
Cancellation of a DSA-linked ERPNext voucher is blocked in ERPNext and must go through the owning DSA document, which reverses operational records. Creators are idempotent (row locks, link fields on ERPNext docs, unique constraints).

## Automation
`DSA Automation Log` tracks reminders (cooldown + max count) and retries (bounded, visible). Recipients are resolved from memberships inside the owning entity/unit chain only.
