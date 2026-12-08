# Workflows
## Application lifecycle (server-side state machine; Frappe Workflow DocType is not used because gates span documents)
Draft -> Document Collection -> Document Verification -> Credit Verification -> Risk Assessment -> Internally Approved | Internally Rejected -> (lender phase, derived) -> Closed; On Hold / Cancelled with reason. Earlier stages advance on document events; the decision comes from submitting the Risk Assessment.

## Lender phase - aggregation policy (`aggregate.py`)
Considered: non-Draft submissions; Rejected/Withdrawn are dead. Parent status = furthest stage reached by any live submission:
| Condition | Parent |
|---|---|
| >=1 non-draft, all Rejected/Withdrawn, >=1 Rejected | Rejected (re-opens when a new submission is made) |
| any Submitted / Query Raised / Under Review | Lender Submission |
| any Sanctioned | Sanctioned |
| any Agreement Pending | Agreement Processing |
| any verified agreement (Agreement Executed) | Ready for Disbursement |
| any money disbursed, and some accepted sanction not fully disbursed | Partially Disbursed |
| accepted sanctions all fully disbursed (>=1) | Disbursed (an un-accepted offer does not block) |
Example: X Query Raised, Y Sanctioned, Z Rejected -> parent **Sanctioned**, `lender_summary` "X: Query Raised; Y: Sanctioned; Z: Rejected"; the three submissions keep their own statuses. Split financing is allowed: several lenders may each have an accepted sanction and disbursements; `sanctioned_amount` / `disbursed_amount` on the parent are sums.

## Lender submission
Draft -> Submitted (gates: internal approval; application documents verified; **this lender's** mandatory requirements Verified/Waived) -> Query Raised <-> Under Review -> Sanctioned -> Agreement Pending -> Agreement Executed -> Partially Disbursed -> Disbursed; Rejected / Withdrawn terminal. An un-accepted sanction past `valid_till` expires and withdraws only that submission.

## Lender document requirement
Pending -> Uploaded (file attached or reused) -> Under Verification -> Verified | Rejected -> (replace file) Uploaded (attempt +1); Waived by Credit Manager/Admin. Verification changes only the requirement it targets.

## Sanction / agreement / disbursement
Sanction (submit) -> Agreement (Draft -> Executed -> Verified by Legal/Credit/Admin) -> Disbursement tranches (draft = request, submit = confirmation with UTR/date). Rules: amount > 0; verified agreement; not above remaining sanction; unique UTR; tranche number never reused (unique key); cancellation allowed only before commission invoicing/receipt; `close_disbursement` records an undrawn balance explicitly.

## Commission and settlement
1. Disbursement submitted -> background job -> one DSA Commission (snapshot) + ledger accrual. Missing/invalid rule => no commission, notification, tracked retries (max 5).
2. Accounts prepares a **Commission Invoice** batch (one lender, one company, period) -> Pending Approval -> approved by a *different* authorised user -> Sales Invoice generated (draft unless settings say submit) -> Invoiced when the invoice is submitted.
3. **Lender Payout Statement**: lines reconcile to commissions (expected vs reported, TDS, variance, dispute). On submit: Payment Entry per Sales Invoice; commission status Partially Received / Received. Excess is flagged Disputed and only the outstanding is applied; write-offs are not posted by this app.
4. **Clawback**: lender amount and franchise recovery approved separately; credit note drafted; franchise recovery applied in the next franchise settlement.
5. **Franchise Settlement**: fetch eligible shares (proportional to amounts received when "release shares only against receipts" is on) -> approve -> Purchase Invoice (TDS by ERPNext) -> partial Payment Entries -> Paid. Agent/employee payouts: Commission Settlement.
6. Application closes only when fully disbursed and all commissions are received/paid.
