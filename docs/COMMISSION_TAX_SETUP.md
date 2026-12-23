# Commission taxes

Open DSA Settings in Desk. The tax switches are site-wide. Review all companies and active lender commission rules before enabling them.

1. Map each company under Company Accounting Configuration. Confirm the invoicing entity, registration, lender billing location, place of supply and charge treatment with accounts.
2. For forward charge, create a company Sales Taxes and Charges Template with exclusive, positive On Net Total rows. Use output liability Tax ledgers named with the component. For example, a confirmed 18% intrastate rate uses Output CGST 9% followed by Output SGST 9%. Interstate uses Output IGST 18%. Union territory tax, exports and multiple places of supply for the same lender on one date need separate review.
3. Under Lender GST Profiles, enter company, lender, effective date, treatment, supplier state code and place of supply code. Select the matching template for forward charge. Leave the template empty for reverse charge. Reverse charge produces a draft for review with a recipient liability note. Check the printed declaration before submission.
4. The latest profile effective on the disbursement date wins. Once any profile exists for a company, every GST-applicable lender for that company needs coverage. Companies without profiles retain the existing single-template calculation with total GST only. Create new dated profiles and templates for rate changes. Avoid editing templates referenced by open commissions.
5. Enable Apply GST on Commission Invoices and mark eligible lender rules GST applicable. Group invoice batches by treatment, state codes, rate and template. Resolve any rounding differences before submission.
6. For lender TDS, map the company TDS receivable account and enable tracking. Set the estimate percentage on applicable dated lender rules. Estimates use gross commission without an annual threshold check. Record actual deductions on the lender payout statement. For payouts configure ERPNext Supplier withholding categories, accounts, rates and thresholds before enabling payout TDS.
7. Verify a new commission and draft invoice on a test site. Compare the DSA Commission Summary with the draft tax rows, then verify ledger postings and settlement against a lender statement. The dashboard shows invoiced tax components by commission calculation date. Existing commissions are not recalculated.

## Company templates and branch routing

On a new site, after mapping Indian INR companies, run `bench --site SITE execute dsa_loan_management.setup.gst.provision` as Administrator. This creates six non-default input/output tax ledgers and four 18% templates per company and assigns them to the company accounting rows. It leaves tax switches unchanged. Review existing custom template mappings before running. The provisioner assumes standard Current Assets and Duties and Taxes groups.

Use **DSA GST Readiness** to review each operating unit. Centralized units normally bill through their business owner. Direct units normally bill through their operator. The receiver saved on the application determines the actual company. Assign the legal entity's ERPNext company before accruing direct commissions. Confirm registration and billing state independently of branch location.

A profile may cover one unit, one lender branch, both or neither. The most specific applicable profile wins. Add a combined profile if separate branch and unit overrides overlap. For standard forward charge, leave the template override blank to select the company's intrastate or interstate template from the two confirmed state codes. A branch name is matched against the application bank link. Reverse charge stays in draft. Verify the invoice layout, registration identifiers and required disclosures before issue. The two-digit fields check format only.

## Supplier bills and reporting

In DSA Commission Settlement for agents or DSA Franchise Settlement for franchise suppliers, select **Apply GST from supplier invoice** for a verified credit-eligible bill. Enter the supplier bill number, date, supplier state code, place of supply state code and total GST. The share or net amount after deductions must equal the tax-exclusive invoice base. Use the template override for a different confirmed rate. Check the component preview after saving. The generated Purchase Invoice verifies input taxes separately from withholding. Employee settlements use journal entries. Ineligible credits and purchase reverse charge require separate accounting review.

**DSA GST Register** shows posted movement on the six provisioned ledgers by company and posting date, including adjustments. It excludes custom ledgers with other names. The net movement does not establish tax due or credit eligibility. Use ERPNext ledger reports for other accounts. The **DSA Commission Summary** uses calculation dates and includes estimates. Neither report prepares a statutory return.

## Registration review

Search Desk for **DSA GST Registration**. Each mapped ERPNext company, lender customer and supplier starts with a Pending record. Use separate records for distinct state registrations or effective periods. To add missing parties after onboarding, run `bench --site SITE execute dsa_loan_management.dsa.doctype.dsa_gst_registration.dsa_gst_registration.provision`. Existing reviews are preserved.

Check the legal name, GSTIN, address and effective dates against the certificate and [GST portal](https://tutorial.gst.gov.in/userguide/taxpayersdashboard/Search_Taxpayer_manual.htm). Record the evidence reference and select Registered. For confirmed non-registration, record evidence, leave GSTIN blank and select Unregistered. Pending means unknown. The application validates standard PAN-based GSTIN format and checksum locally. It does not query the government portal. Keep the ERPNext master Tax ID consistent with the registration used for the invoice. Review multiple registrations separately.

Link both registrations on each lender GST profile before activation. Profile validation checks the effective start date. Invoice generation and submission recheck the posting date. For eligible input GST, link the company and supplier registrations on the settlement. The supplier state must match the reviewed registration on the supplier bill date. This does not retroactively change submitted invoices.

## Historical invoice review

Open **DSA GST Invoice Review** in Desk. Filter by company, invoice type, posting date or payment status. Follow the Company Record and Party Record links to review the evidence. The report checks registration periods using the supplier bill date when available and otherwise the posting date. Multiple applicable registrations require a decision about the actual billing location. Existing Charges includes all taxes and charges. A zero total alone cannot establish whether GST was omitted. The report does not edit or reissue invoices.
