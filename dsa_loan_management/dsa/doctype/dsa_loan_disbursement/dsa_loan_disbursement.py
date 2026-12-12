import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, getdate, nowdate

from dsa_loan_management import attribution, workflow

TOL = 0.005


def confirmed_total(sanction, exclude=None):
	filters = {"sanction": sanction, "docstatus": 1}
	if exclude:
		filters["name"] = ("!=", exclude)
	return flt(sum(frappe.get_all("DSA Loan Disbursement", filters=filters, pluck="amount")))


class DSALoanDisbursement(Document):
	def validate(self):
		attribution.sync_scope_from_application(self)
		if (self.amount or 0) <= 0:
			frappe.throw(_("Disbursement amount must be greater than zero."), frappe.ValidationError)
		s = frappe.db.get_value("DSA Loan Sanction", self.sanction, ["docstatus", "status", "sanctioned_amount", "disbursement_closed"], as_dict=True)
		if s.docstatus != 1 or s.status != "Accepted":
			frappe.throw(_("Disbursement requires an accepted sanction with a verified agreement."), frappe.ValidationError)
		self.sanctioned_amount = s.sanctioned_amount
		self.previously_disbursed = confirmed_total(self.sanction, self.name)
		self.balance_after = s.sanctioned_amount - self.previously_disbursed - self.amount
		if self.balance_after < -TOL:
			frappe.throw(_("Amount exceeds the undisbursed sanction balance ({0}).").format(
				s.sanctioned_amount - self.previously_disbursed), frappe.ValidationError)

	def before_submit(self):
		s = frappe.db.get_value("DSA Loan Sanction", self.sanction, ["sanctioned_amount", "disbursement_closed"], as_dict=True, for_update=True)
		agreement = frappe.db.get_value("DSA Loan Agreement", {"sanction": self.sanction, "status": "Verified"}, "name")
		if not agreement:
			frappe.throw(_("A verified agreement is required before disbursement."), frappe.ValidationError)
		if s.disbursement_closed:
			frappe.throw(_("Disbursement on this sanction has been closed."), frappe.ValidationError)
		prev = confirmed_total(self.sanction, self.name)
		if prev + self.amount > s.sanctioned_amount + TOL:
			frappe.throw(_("Amount exceeds the undisbursed sanction balance."), frappe.ValidationError)
		if not (self.disbursement_date and self.utr_number):
			frappe.throw(_("Disbursement date and UTR / reference are required to confirm."), frappe.ValidationError)
		if getdate(self.disbursement_date) > getdate(nowdate()):
			frappe.throw(_("Disbursement date cannot be in the future."), frappe.ValidationError)
		dup = frappe.db.get_value("DSA Loan Disbursement", {"utr_number": self.utr_number, "sanction": self.sanction,
								  "docstatus": 1, "name": ("!=", self.name)}, "name")
		if dup:
			frappe.throw(_("UTR {0} is already recorded in {1}.").format(self.utr_number, dup), frappe.ValidationError)
		self.previously_disbursed, self.sanctioned_amount = prev, s.sanctioned_amount
		self.balance_after = s.sanctioned_amount - prev - self.amount
		sanction_link = frappe.db.get_value("DSA Loan Sanction", self.sanction, "bank_link")
		if self.bank_link and self.bank_link != sanction_link:
			frappe.throw(_("Disbursement lender submission does not match the sanction."), frappe.ValidationError)
		last = frappe.db.sql("select coalesce(max(tranche_no),0) from `tabDSA Loan Disbursement` where sanction=%s and docstatus in (1,2)", self.sanction)[0][0]
		self.tranche_no = int(last) + 1  # sequence never reused, even after cancellation
		self.tranche_key = f"{self.sanction}::{self.tranche_no}"  # unique index = DB-level duplicate-sequence guard
		self.is_final_tranche = 1 if abs(self.balance_after) <= TOL else 0
		self.status = "Confirmed"

	def on_submit(self):
		recompute_totals(self.sanction)
		frappe.enqueue("dsa_loan_management.commission.create_commission_for_disbursement", disbursement=self.name,
					   queue="default", enqueue_after_commit=True, job_id=f"dsa_commission::{self.name}", deduplicate=True)

	def on_cancel(self):
		com = frappe.db.get_value("DSA Commission", {"disbursement": self.name, "status": ("not in", ["Cancelled", "Superseded"])},
								  ["name", "status"], as_dict=True)
		if com and com.status != "Accrued":
			frappe.throw(_("Commission {0} is already {1}; reverse the accounting first.").format(com.name, com.status), frappe.ValidationError)
		if com:
			from dsa_loan_management import commission
			commission.cancel_commission(com.name, "Disbursement cancelled")
		self.db_set("status", "Cancelled")
		recompute_totals(self.sanction)

	@frappe.whitelist()
	def reconcile(self, reference, reconciled_on=None):
		if self.docstatus != 1:
			frappe.throw(_("Only confirmed disbursements can be reconciled."), frappe.ValidationError)
		if not set(frappe.get_roles()) & {"Accounts Executive", "DSA Admin", "DSA Owner"} and frappe.session.user != "Administrator":
			frappe.throw(_("Only Accounts can reconcile disbursements."), frappe.PermissionError)
		frappe.has_permission(self.doctype, "read", self, throw=True)
		self.db_set({"reconciled": 1, "reconciled_on": reconciled_on or nowdate(), "reconciled_by": frappe.session.user,
					 "reconciliation_reference": reference})


def recompute_totals(sanction_name: str) -> None:
	"""Single place that derives disbursement state for sanction, lender submission and application."""
	s = frappe.db.get_value("DSA Loan Sanction", sanction_name, ["sanctioned_amount", "bank_link", "application", "disbursement_closed"], as_dict=True, for_update=True)
	total = confirmed_total(sanction_name)
	full = total >= s.sanctioned_amount - TOL or bool(s.disbursement_closed)
	frappe.db.set_value("DSA Loan Sanction", sanction_name, {"disbursed_amount": total, "pending_amount": s.sanctioned_amount - total})
	link_status = frappe.db.get_value("DSA Application Bank Link", s.bank_link, "status")
	ds = "Fully Disbursed" if full and total > 0 else "Partially Disbursed" if total > 0 else "Not Started"
	target_link = "Disbursed" if ds == "Fully Disbursed" else "Partially Disbursed" if ds == "Partially Disbursed" else "Agreement Executed"
	frappe.db.set_value("DSA Application Bank Link", s.bank_link, {"total_disbursed": total, "disbursement_status": ds})
	if link_status != target_link:
		ok = workflow.LINK_TRANSITIONS.get(link_status, set())
		if target_link in ok:
			frappe.db.set_value("DSA Application Bank Link", s.bank_link, "status", target_link)
		elif link_status == "Disbursed" and target_link == "Agreement Executed":
			frappe.db.set_value("DSA Application Bank Link", s.bank_link, "status", "Agreement Executed")
	workflow.refresh_application(s.application)  # parent totals/status derived from ALL submissions


@frappe.whitelist()
def close_disbursement(sanction, reason):
	"""Mark a sanction fully disbursed when the borrower will not draw the remainder."""
	if not set(frappe.get_roles()) & {"Credit Manager", "DSA Admin", "DSA Owner"} and frappe.session.user != "Administrator":
		frappe.throw(_("Not permitted."), frappe.PermissionError)
	frappe.has_permission("DSA Loan Sanction", "read", sanction, throw=True)
	if not reason:
		frappe.throw(_("Reason is required."), frappe.ValidationError)
	if confirmed_total(sanction) <= 0:
		frappe.throw(_("Nothing has been disbursed yet."), frappe.ValidationError)
	frappe.db.set_value("DSA Loan Sanction", sanction, {"disbursement_closed": 1, "disbursement_closed_reason": reason})
	recompute_totals(sanction)
