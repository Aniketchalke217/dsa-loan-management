# Roles and Permissions
Roles (auto-created): DSA Owner, DSA Admin, Franchise Owner, Franchise Manager, Branch Manager, Sales Manager, Sales Executive, Telecaller, DSA Agent, Document Executive, Verification Executive, Credit Manager, Credit Analyst, Loan Processing Executive, Relationship Manager, Legal Executive, Technical Executive, Accounts Executive, plus the original DSA Organization Manager and DSA Staff. ERPNext's `Sales Manager` and `Accounts Manager` are reused (Accounts Manager approves commission batches/settlements).

## Layers
1. **DocType role permissions** (who may read / write / create / submit).
2. **Data reach** (`permissions.py`; `permission_query_conditions` + `has_permission` hooks for 26 doctypes; applies to lists, reports, link queries, API and dashboards):
   * entity-wide: DSA Owner, DSA Admin, Credit Manager, Accounts Executive, Owner/Admin memberships, and Franchise Owner/Manager for *Franchise-type* entities;
   * unit-wide (unit + descendants): Branch Manager, Franchise roles at unit level, Sales Manager, Document / Verification / Loan Processing / Credit Analyst / Legal / Technical;
   * assigned-only: Sales Executive, Telecaller, Relationship Manager, DSA Agent (own referrals via the agent record).
   No active membership -> no loan data.
3. **Field level (permlevel 1)**: applicant PAN, Aadhaar last-4, monthly income, existing EMI; bureau-request PAN; risk-assessment verified income, bank balance, bounces, banking notes, obligations. Parent permission rows govern the child-table fields (so `frappe.client.get`, `get_list(parent_doctype=...)` and exports are covered); runtime tests assert this with real users. Not granted to Telecaller, Accounts Executive, DSA Agent, System Manager.

## System Manager is technical
For the sensitive doctypes (loan application, loan & lender documents, verification, bureau request/report, risk assessment, sanction, agreement, clawback, payout statement) the System Manager bypass is **disabled**: only real DSA scope grants access. System Manager keeps administration of configuration doctypes. Administrator remains a superuser (Frappe limitation).

## Whitelisted methods
Each method validates (a) document permission through `frappe.has_permission` (so reach rules apply), (b) a role gate (`assert_role`), and (c) business state. Maker-checker applies to: document verification, commission invoice approval, clawback approval, franchise settlement approval, commission adjustment submission.

## Files
Sensitive attachments must be **private files** (checked against the File record, not only the URL). Download is authorised by Frappe through read permission on the attached document, which passes through the hooks above.

## Masking and logging
`permissions.mask()` fully masks short values and keeps the last 4 characters otherwise. Provider error text is never persisted (it may echo PII); failures log the exception class only. PAN is stored as a keyed HMAC for identity and masked (`XXXXXX1234`) for display; only the applicant child row holds the PAN (permlevel 1). Aadhaar: last 4 digits only.

## Compatibility choice (needs confirmation)
Legacy `DSA Organization Manager` and `DSA Staff` keep their original global visibility of organisation-structure doctypes (entity / unit / membership / team / agent) but get no loan data.
