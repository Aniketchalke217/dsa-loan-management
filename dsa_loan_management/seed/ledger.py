"""Commission adjustments (no ERPNext dependency) and, when the company's chart of accounts allows it, the accounting flow:
commission invoices -> lender payout statements -> franchise / agent / employee settlements -> clawbacks.
Every accounting step is guarded: a missing account or an ERPNext rule skips only that step and is reported."""
from __future__ import annotations

import frappe
from frappe.utils import add_days, flt, getdate, nowdate

from . import core, org
from .core import REPORT, ago, guarded, make


# ------------------------------------------------------------------ adjustments
def seed_adjustments():
	coms = frappe.get_all("DSA Commission", filters={"status": "Accrued", "sales_invoice": ("is", "not set")},
						  fields=["name", "gross_commission"], order_by="creation asc")
	for i, c in enumerate(coms[:12]):
		gross = flt(c.gross_commission)
		if gross < 2000:
			continue
		kind = i % 4
		share_row, amount, reason = None, 0, ""
		if kind == 0:
			amount, reason = int(round(gross * 0.05)), "Lender credited a quarterly volume-slab incentive on this disbursement."
		elif kind == 1:
			amount, reason = -int(round(gross * 0.03)), "Sourcing-channel code corrected by the lender; processing-fee share reversed."
		elif kind == 2:
			row = frappe.db.get_value("DSA Commission Share", {"parent": c.name, "share_type": "Employee Commission"}, ["name", "amount"], as_dict=True)
			if not row:
				continue
			share_row, amount, reason = row.name, int(round(flt(row.amount) * 0.10)), "Incentive true-up as per the branch scorecard for the month."
		else:
			amount, reason = 1500, "Insurance cross-sell commission added to this file."
		if not amount or frappe.db.exists("DSA Commission Adjustment", {"commission": c.name, "reason": reason}):
			REPORT.skip("DSA Commission Adjustment")
			continue
		with guarded(f"adjustment {c.name}"):
			adj = frappe.get_doc({"doctype": "DSA Commission Adjustment", "commission": c.name, "share_row": share_row, "amount": amount,
								  "reason": reason}).insert(ignore_permissions=True)
			adj.submit()
			REPORT.made("DSA Commission Adjustment")


# ------------------------------------------------------------------ accounting discovery
def _first(doctype, filters, order="creation asc"):
	return frappe.db.get_value(doctype, filters, "name", order_by=order)


def discover(company):
	c = frappe.get_doc("Company", company)
	acc = lambda extra, like=None: (frappe.db.get_value("Account", {"company": company, "is_group": 0, "disabled": 0, **extra,
																	**({"account_name": ("like", like)} if like else {})}, "name"))
	income = c.default_income_account or acc({"root_type": "Income"})
	expense = acc({"root_type": "Expense"}, "%Commission%") or acc({"root_type": "Expense", "account_type": "Expense Account"})
	tds = acc({"root_type": "Asset"}, "%TDS Receivable%") or acc({"root_type": "Asset"}, "%TDS%")
	bank = c.default_bank_account or acc({"account_type": "Bank"})
	charges = acc({"root_type": "Expense"}, "%Bank Charges%")
	template = frappe.db.get_value("Sales Taxes and Charges Template", {"company": company, "disabled": 0, "is_default": 1}, "name")
	return dict(cost_center=c.cost_center, income=income, expense=expense, tds=tds, bank=bank, charges=charges, template=template)


def setup_accounting(company):
	d = discover(company)
	missing = [k for k in ("cost_center", "income", "expense", "bank") if not d[k]]
	if missing:
		REPORT.note(f"Accounting skipped: could not find {', '.join(missing)} for company {company}. Set them in DSA Settings and re-run.")
		return None
	grp = frappe.db.get_value("Item Group", "Services") or frappe.db.get_value("Item Group", {"is_group": 0}, "name")
	for code, name in (("DSA-LENDER-COMMISSION", "DSA Lender Commission"), ("DSA-PAYOUT-SERVICE", "DSA Partner Payout")):
		with guarded(f"item {code}"):
			if not frappe.db.exists("Item", code):
				frappe.get_doc({"doctype": "Item", "item_code": code, "item_name": name, "item_group": grp, "stock_uom": "Nos", "is_stock_item": 0,
								"include_item_in_manufacturing": 0, "description": name}).insert(ignore_permissions=True)
				REPORT.made("Item")
	mop = "NEFT / RTGS Transfer"
	with guarded("mode of payment"):
		if not frappe.db.exists("Mode of Payment", mop):
			frappe.get_doc({"doctype": "Mode of Payment", "mode_of_payment": mop, "type": "Bank",
							"accounts": [{"company": company, "default_account": d["bank"]}]}).insert(ignore_permissions=True)
			REPORT.made("Mode of Payment")
	s = frappe.get_doc("DSA Settings")
	s.commission_item, s.payout_item = "DSA-LENDER-COMMISSION", "DSA-PAYOUT-SERVICE"
	row = next((r for r in s.accounting if r.company == company), None) or s.append("accounting", {"company": company})
	row.update({"cost_center": d["cost_center"], "income_account": d["income"], "commission_expense_account": d["expense"],
				"sales_taxes_template": d["template"], "tds_receivable_account": d["tds"], "bank_charges_account": d["charges"]})
	s.gst_enabled = 1 if d["template"] else 0
	s.tds_enabled = 1 if d["tds"] else 0
	s.save(ignore_permissions=True)
	REPORT.note(f"Accounting configured for {company} (GST {'on' if s.gst_enabled else 'off'}, lender TDS {'on' if s.tds_enabled else 'off'}).")
	return mop


# ------------------------------------------------------------------ flow
def seed_accounting(company, mop):
	# 1. commission invoice batches, one per lender / receiver, at different stages
	groups = {}
	for c in frappe.get_all("DSA Commission", filters={"status": "Accrued", "sales_invoice": ("is", "not set"), "commission_invoice": ("is", "not set"),
													   "company": company},
							fields=["name", "lender", "commission_receiver_entity", "calculation_date"], order_by="calculation_date asc"):
		groups.setdefault((c.lender, c.commission_receiver_entity), []).append(c)
	stages = ["Invoiced", "Invoiced", "Invoiced", "Invoice Drafted", "Approved", "Pending Approval", "Draft"]
	batches = []
	for i, ((lender, receiver), coms) in enumerate(sorted(groups.items())):
		target = stages[i % len(stages)]
		with guarded(f"commission invoice {lender}"):
			if frappe.db.exists("DSA Commission Invoice Item", {"commission": ("in", [c.name for c in coms])}):
				REPORT.skip("DSA Commission Invoice")
				continue
			first = min(getdate(c.calculation_date) for c in coms)
			b = frappe.get_doc({"doctype": "DSA Commission Invoice", "lender": lender, "company": company, "receiver_entity": receiver,
								"period_from": first, "period_to": nowdate(), "invoice_date": add_days(nowdate(), -2),
								"remarks": "Monthly commission claim as per lender payout grid.",
								"items": [{"commission": c.name} for c in coms]}).insert(ignore_permissions=True)
			REPORT.made("DSA Commission Invoice")
			if target != "Draft":
				b.submit_for_approval()
			if target in ("Approved", "Invoice Drafted", "Invoiced"):
				b.reload(); b.approve()
			if target in ("Invoice Drafted", "Invoiced"):
				b.reload(); b.generate_invoice()
			if target == "Invoiced":
				b.reload()
				si = frappe.get_doc("Sales Invoice", b.sales_invoice)
				if si.docstatus == 0:
					si.submit()
				batches.append(b.name)
	# 2. lender payout statements for the invoiced batches (first fully paid, others with short payments / TDS)
	s = frappe.get_cached_doc("DSA Settings")
	for n, bname in enumerate(batches):
		with guarded(f"payout statement {bname}"):
			b = frappe.get_doc("DSA Commission Invoice", bname)
			if frappe.db.exists("DSA Payout Statement Item", {"commission_invoice": bname}):
				REPORT.skip("DSA Lender Payout Statement")
				continue
			items = []
			for k, it in enumerate(b.items):
				com = frappe.db.get_value("DSA Commission", it.commission, ["invoice_total", "gross_commission"], as_dict=True)
				tds = round(flt(com.gross_commission) * 0.02, 2) if s.tds_enabled else 0
				reported = flt(com.invoice_total) - tds
				row = {"commission": it.commission, "reported_amount": reported, "tds_amount": tds}
				if n == 1 and k == 0:
					reported = round(reported * 0.9, 2)
					row.update(reported_amount=reported, dispute_status="Disputed", dispute_notes="Lender paid net of a disputed processing-fee deduction; raised with the regional DSA manager.")
				items.append(row)
			f = core.private_file(f"{bname}-lender-statement.pdf", f"Payout statement - {b.lender}", [f"Batch: {bname}", f"Lender: {b.lender}", "Commission payout advice."])
			st = frappe.get_doc({"doctype": "DSA Lender Payout Statement", "lender": b.lender, "company": company, "receiver_entity": b.receiver_entity,
								 "statement_date": add_days(nowdate(), -1), "period_from": b.period_from, "period_to": b.period_to, "statement_file": f,
								 "mode_of_payment": mop, "receipt_reference": f"UTR{core.digits(bname, 12)}", "receipt_date": add_days(nowdate(), -1),
								 "items": items}).insert(ignore_permissions=True)
			st.submit()
			core.fix_attachment("DSA Lender Payout Statement", st.name, "statement_file")
			REPORT.made("DSA Lender Payout Statement")
	# 3. franchise settlements
	for ent in [e for e in org.ENTITIES if org.ENTITIES[e][1] == "Franchise"]:
		with guarded(f"franchise settlement {ent}"):
			fe = org.entity(ent)
			if not frappe.db.exists("DSA Commission Share", {"beneficiary_doctype": "DSA Entity", "beneficiary": fe, "share_type": "Franchise Share", "status": ("in", ("Accrued", "Partially Paid"))}):
				continue
			doc = frappe.new_doc("DSA Franchise Settlement")
			doc.update({"franchise_entity": fe, "company": company, "period_from": ago(400), "period_to": nowdate(), "remarks": "Franchise share for lender receipts of the period."})
			if not doc.fetch_eligible():
				continue
			REPORT.made("DSA Franchise Settlement")
			doc.reload(); doc.submit_for_approval(); doc.reload(); doc.approve(); doc.reload(); doc.generate_invoice()
			doc.reload()
			doc.record_payment(round(flt(doc.net_payable) * 0.6, 2), mop, f"NEFT{core.digits(doc.name, 10)}", nowdate(), add_days(nowdate(), -1))
	# 4. agent and employee payouts
	done = 0
	for share in frappe.get_all("DSA Commission Share", filters={"share_type": ("in", ("Agent Commission", "Employee Commission")), "status": "Accrued"},
								fields=["name", "parent", "beneficiary_doctype", "beneficiary", "outstanding_amount"], order_by="creation asc"):
		if done >= 8:
			break
		with guarded(f"payout {share.parent} {share.beneficiary}"):
			com = frappe.db.get_value("DSA Commission", share.parent, ["company", "received_amount", "tds_deducted", "invoice_total", "status"], as_dict=True)
			if com.company != company or flt(com.received_amount) <= 0 or com.status == "Cancelled":
				continue
			ratio = (flt(com.received_amount) + flt(com.tds_deducted)) / flt(com.invoice_total)
			from dsa_loan_management.utils import finance
			amt = finance.releasable_amount(share.outstanding_amount, 0, ratio)
			if amt <= 0:
				continue
			st = frappe.get_doc({"doctype": "DSA Commission Settlement", "settlement_type": "Payout To Beneficiary", "posting_date": add_days(nowdate(), -1),
								 "company": company, "party_doctype": share.beneficiary_doctype, "party": share.beneficiary, "mode_of_payment": mop,
								 "reference_no": f"PAY{core.digits(share.name, 9)}", "reference_date": add_days(nowdate(), -1),
								 "items": [{"commission": share.parent, "share_row": share.name, "amount": amt}]}).insert(ignore_permissions=True)
			st.submit()
			REPORT.made("DSA Commission Settlement")
			done += 1
	# 5. clawbacks on received commissions
	reasons = [("Draft", "Customer prepaid the loan within the lender's clawback window; lender reversed part of the payout."),
			   ("Pending Approval", "Disbursement cancelled by the lender after a title defect; commission to be recovered."),
			   ("Approved", "Lender debited commission for a sourcing-quality exception on this file."),
			   ("Rejected", "Clawback raised in error by the lender operations desk; file was outside the window.")]
	recv = frappe.get_all("DSA Commission", filters={"company": company, "received_amount": (">", 0), "status": ("in", ("Received", "Partially Received"))},
						  fields=["name", "lender", "gross_commission"], order_by="creation asc")
	for (target, reason), c in zip(reasons, recv):
		with guarded(f"clawback {c.name}"):
			if frappe.db.exists("DSA Commission Clawback", {"commission": c.name}):
				continue
			ev = core.private_file(f"{c.name}-clawback-advice.pdf", "Lender clawback advice", [f"Commission: {c.name}", reason])
			cb = frappe.get_doc({"doctype": "DSA Commission Clawback", "commission": c.name, "lender_reference": f"CLB/{core.digits(c.name, 6)}",
								 "clawback_date": add_days(nowdate(), -3), "reason": reason, "evidence": ev,
								 "lender_clawback_amount": round(flt(c.gross_commission) * 0.25, 2)}).insert(ignore_permissions=True)
			REPORT.made("DSA Commission Clawback")
			if target != "Draft":
				cb.submit_for_approval()
			if target == "Approved":
				cb.reload(); cb.approve("Approved after review of the lender advice.")
			if target == "Rejected":
				cb.reload(); cb.reject("Outside the clawback window per the lender agreement.")
