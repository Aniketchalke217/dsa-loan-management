# Integrations
## Frappe CRM
`dsa_*` custom fields on CRM Lead / Deal (idempotent). Deal inherits origin from its lead. Desk button *DSA -> Create Loan Application* on CRM Deal -> `api.create_application_from_deal` (customer get-or-create with DB-level duplicate protection, application, checklist). Assumed v16 names: `CRM Deal.lead`, `lead_owner`, `deal_owner`, `mobile_no`, `email`, `source`, `CRM Lead Source.source_name`; verify on your site. The CRM Vue UI does not run desk scripts.
## ERPNext
Customer / Contact / Employee / Company / Supplier; Sales Invoice, Purchase Invoice (with Tax Withholding Category), Payment Entry, Journal Entry, Credit Note. `dsa_*` link fields on those vouchers give traceability and drive the cancellation guard. Uses `get_payment_entry` and `make_return_doc`; **unexecuted** against a live v16 site.
## Duplicate customers
`DSA Customer Identity` (primary key = mobile / email / PAN-HMAC) is written by Customer hooks and Contact hooks, so API, lead conversion, manual Customer creation and Contact edits all hit the same DB unique constraint. A Customer created without any identifier cannot be checked.
## Credit bureau (no real bureau is connected)
Manual mode by default. Implement `credit.providers.CreditBureauProvider`, register `dsa_credit_bureau_providers = {"key": "app.module.Class"}` in another app's hooks, set Mode=API, Provider Key and credentials (stored as encrypted Password field) in DSA Settings. Needs a bureau contract + sandbox credentials; consent capture is enforced. Untested with any provider.
## Lender APIs (none shipped)
Implement `lenders.providers.LenderProvider`, register `dsa_lender_providers`, set the lender to API mode. Manual lenders are unaffected.
## Email / SMS
In-app notifications only. Email/SMS to customers/lenders needs configured outgoing email / SMS gateway and is not implemented.
