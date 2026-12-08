# Installation, Migration, Verification, Backup and Restore
Target: Frappe v16.62.1, ERPNext v16.62.0, Frappe CRM v16.5.1, Python 3.14.x, MariaDB 11.8, Bench 5.31, site `dsa-management.localhost`. This guide was **not executed** by the author's tooling (no bench in the build sandbox); commands follow standard bench usage - run them first on a copy.

## 0. Back up (always)
```bash
cd ~/frappe-bench
bench --site dsa-management.localhost backup --with-files
ls -la sites/dsa-management.localhost/private/backups/    # note the newest .sql.gz and files archives
```

## A. Fresh installation (new site)
```bash
cd ~/frappe-bench
bench get-app crm --branch version-16
bench get-app <your-repo-url> --branch develop        # or copy the app folder into apps/dsa_loan_management
bench new-site dsa-management.localhost --admin-password <choose>
bench --site dsa-management.localhost install-app erpnext
bench --site dsa-management.localhost install-app crm
bench --site dsa-management.localhost install-app dsa_loan_management
bench --site dsa-management.localhost migrate
bench build --app dsa_loan_management
bench --site dsa-management.localhost clear-cache
bench restart        # development: stop and re-run `bench start`
```
Install steps are given one app per command on purpose; `install-app` accepts several apps but one-per-line makes failures easy to localise.

## B. Upgrading an existing installation
1. Backup (section 0). Test the whole procedure on a restored copy first.
2. Replace the app source with this ZIP's content (keep `.git`), review `git diff`, commit on `develop`.
3. `bench --site dsa-management.localhost migrate`
   * syncs new DocTypes and the additive fields on the three original DocTypes;
   * runs `patches.txt` (post_model_sync): legacy accounting settings -> per-company table, customer identity backfill, lender-specific checklist backfill, application summary refresh;
   * runs `after_migrate` setup (idempotent: roles, custom fields, master data, CRM permissions, role profiles, number cards, workspace). Existing settings, roles and masters are never overwritten.
4. `bench build --app dsa_loan_management && bench --site dsa-management.localhost clear-cache && bench restart`

**Migration is designed to be non-destructive and repeatable** (additive schema, idempotent setup, no deletes), but this has **not been verified on a real site**. Treat it as unverified until you have migrated a restored copy twice and confirmed row counts.

Schema changes you should know about (v1 -> this version): `DSA Loan Application.accepted_bank_link` is no longer used (column remains in the database, harmless); DSA Settings flat accounting fields moved to the *Company Accounting Configuration* table (patch copies old values for the default company); `DSA Commission Settlement` no longer handles lender receipts or franchise payouts (use *DSA Lender Payout Statement* and *DSA Franchise Settlement*).

## C. Verify
```bash
bench --site dsa-management.localhost console
>>> frappe.db.count("DocType", {"module": "DSA"})                              # 53 expected (50 new/changed + 3 original)
>>> [r for r in ("DSA Owner","Credit Manager","Accounts Executive") if not frappe.db.exists("Role", r)]   # []
>>> frappe.get_meta("CRM Lead").has_field("dsa_origin_unit")                  # True
>>> frappe.get_meta("Payment Entry").has_field("dsa_statement")               # True
>>> frappe.db.exists("Workspace", "DSA"), frappe.db.count("Number Card", {"module": "DSA"})
```
Then run the test suites (`TESTING.md`) on a **disposable** site.

## D. Mandatory configuration
1. **DSA Settings** -> *Company Accounting Configuration*: one row per company (cost centre, income account, commission expense account, GST Sales Taxes template, TDS receivable account). Every account must belong to that row's company (validated). Set *Commission Service Item* and *Payout Service Item*.
2. GST / TDS: enable only if applicable. GST rate is **derived from the company's configured template**; payout TDS uses ERPNext *Tax Withholding Category* set on the DSA Entity / DSA Agent. Nothing is hard-coded - tax policy needs your accountant's confirmation (see KNOWN_ISSUES).
3. Each DSA Entity: ERPNext Company, Supplier, Tax Withholding Category (franchise payouts). Each DSA Agent: Supplier, category. Each DSA Lender: ERPNext Customer.
4. Masters: Loan Products (required documents with effective dates), Lender Loan Products (documents, eligibility, geography), Lender Branches, **DSA Commission Rules** (+ slabs, share rules).
5. Users + Employees, Active **DSA Unit Memberships** (they grant data reach), roles / Role Profiles. CRM users also need *Sales User*.

## E. Backup restore / rollback
```bash
bench --site dsa-management.localhost restore <path-to-backup>.sql.gz \
  --with-public-files <public-files.tar> --with-private-files <private-files.tar>
git -C apps/dsa_loan_management checkout <previous-commit>
bench --site dsa-management.localhost migrate && bench restart
```
Restore overwrites the site database: you lose anything created after the backup. There is no automatic down-migration; the additive fields and custom fields are left in place on rollback (harmless) and can be removed through *Customize Form* if required.
