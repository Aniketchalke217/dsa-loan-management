"""End-to-end lifecycle + commission tests. Need a Frappe site: bench --site <site> run-tests --app dsa_loan_management
--module dsa_loan_management.tests.test_lifecycle"""
import frappe
from frappe.utils import nowdate

from dsa_loan_management import checklist, commission, workflow
from dsa_loan_management.tests import factory as fx
from dsa_loan_management.tests.compat import DSATestCase


class TestLifecycle(DSATestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.entity = fx.make_entity(company=fx.available_company())
		self.unit = fx.make_unit(self.entity)
		self.lender = fx.make_lender()
		self.product = fx.make_product()
		self.llp = fx.make_lender_product(self.lender, self.product)
		self.rule = frappe.get_doc({"doctype": "DSA Commission Rule", "rule_name": "R" + fx.uid(), "rule_type": "Lender Commission",
									"lender": self.lender.name, "calculation_base": "Disbursed Amount", "calculation_type": "Percentage", "value": 1.0}).insert()
		self.customer = fx.make_customer(owner=self.entity.name)
		self.app = fx.make_application(self.unit, self.entity, self.product, self.customer)

	# -- application / attribution ---------------------------------------------------------------
	def test_application_created_with_checklist_and_log(self):
		self.assertEqual(self.app.status, "Draft")
		self.assertTrue(self.app.name.startswith("DSA-APP-"))
		self.assertEqual(checklist.generate_checklist(self.app.name), 1)
		self.assertEqual(checklist.generate_checklist(self.app.name), 0)  # idempotent

	def test_multiple_applications_per_customer(self):
		second = fx.make_application(self.unit, self.entity, self.product, self.customer)
		self.assertNotEqual(second.name, self.app.name)

	def test_origin_is_immutable_but_reassignment_works(self):
		other = fx.make_unit(self.entity, "Branch", self.unit)
		self.app.reload()
		self.app.dsa_origin_unit = other.name
		with self.assertRaises(frappe.ValidationError):
			self.app.save()
		from dsa_loan_management import api
		api.reassign_application(self.app.name, assigned_unit=other.name, reason="test")
		self.app.reload()
		self.assertEqual(self.app.assigned_unit, other.name)
		self.assertEqual(self.app.dsa_origin_unit, self.unit.name)

	def test_status_cannot_be_edited_directly(self):
		self.app.reload(); self.app.status = "Disbursed"
		with self.assertRaises(frappe.ValidationError):
			self.app.save()

	def test_duplicate_customer_detection(self):
		from dsa_loan_management import customers
		c = frappe.get_doc("Customer", self.customer)
		self.assertEqual(customers.get_or_create_customer("Same", c.dsa_mobile_normalized, None, None, {"relationship_owner": self.entity.name}), c.name)
		other = fx.make_entity()
		with self.assertRaises(customers.DuplicateCustomerError):
			customers.get_or_create_customer("Same", c.dsa_mobile_normalized, None, None, {"relationship_owner": other.name})

	# -- gates -----------------------------------------------------------------------------------
	def test_cannot_submit_to_lender_without_internal_approval(self):
		link = frappe.get_doc({"doctype": "DSA Application Bank Link", "application": self.app.name, "lender": self.lender.name,
							   "lender_loan_product": self.llp.name}).insert()
		with self.assertRaises(frappe.ValidationError):
			link.submit_to_lender()

	def test_duplicate_active_bank_link_blocked(self):
		args = {"doctype": "DSA Application Bank Link", "application": self.app.name, "lender": self.lender.name, "lender_loan_product": self.llp.name}
		frappe.get_doc(args).insert()
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc(args).insert()

	def test_credit_request_requires_consent(self):
		req = frappe.get_doc({"doctype": "DSA Credit Bureau Request", "application": self.app.name, "applicant_name": "A", "consent_obtained": 0}).insert()
		with self.assertRaises(frappe.ValidationError):
			req.submit_request()

	# -- full path through disbursement + commission ----------------------------------------------
	def _advance_to_ready_for_disbursement(self):
		name = self.app.name
		for st in ("Document Collection", "Document Verification", "Credit Verification", "Risk Assessment", "Internally Approved", "Lender Submission"):
			workflow.transition(name, st, system=True)
		frappe.db.set_value("DSA Loan Application", name, "internal_approval_status", "Approved")
		link = frappe.get_doc({"doctype": "DSA Application Bank Link", "application": name, "lender": self.lender.name,
							   "lender_loan_product": self.llp.name}).insert()
		workflow.transition_link(link.name, "Submitted")
		san = frappe.get_doc({"doctype": "DSA Loan Sanction", "bank_link": link.name, "sanction_reference": "S1", "sanction_date": nowdate(),
							  "sanctioned_amount": 2000000, "interest_rate": 8.5, "tenure_months": 240, "sanction_letter": fx.private_pdf("x")}).insert().submit()
		agr = frappe.get_doc({"doctype": "DSA Loan Agreement", "sanction": san.name, "agreement_file": fx.private_pdf("a")}).insert()
		agr.mark_executed(); agr.reload(); agr.verify()
		return link, san

	def _disburse(self, san, amount, utr):
		d = frappe.get_doc({"doctype": "DSA Loan Disbursement", "sanction": san.name, "amount": amount, "disbursement_date": nowdate(), "utr_number": utr}).insert()
		d.submit()
		return d

	def test_partial_then_full_disbursement(self):
		link, san = self._advance_to_ready_for_disbursement()
		self._disburse(san, 500000, "U1")
		self.assertEqual(frappe.db.get_value("DSA Loan Application", self.app.name, "status"), "Partially Disbursed")
		self.assertEqual(frappe.db.get_value("DSA Application Bank Link", link.name, "disbursement_status"), "Partially Disbursed")
		with self.assertRaises(frappe.ValidationError):
			self._disburse(san, 1600000, "U2")  # exceeds balance
		self._disburse(san, 1500000, "U3")
		self.assertEqual(frappe.db.get_value("DSA Loan Application", self.app.name, "status"), "Disbursed")

	def test_commission_created_once_per_disbursement_and_ledger(self):
		_, san = self._advance_to_ready_for_disbursement()
		d = self._disburse(san, 1000000, "U9")
		c1 = commission.create_commission_for_disbursement(d.name)
		c2 = commission.create_commission_for_disbursement(d.name)
		self.assertEqual(c1, c2)
		com = frappe.get_doc("DSA Commission", c1)
		self.assertEqual(com.gross_commission, 10000.0)
		self.assertEqual(com.outstanding_amount, 10000.0)
		led = frappe.get_all("DSA Commission Ledger", filters={"commission": c1, "ledger_type": "Receivable"}, fields=["debit"])
		self.assertEqual(sum(l.debit for l in led), 10000.0)
		commission.post_adjustment(c1, -500, "clawback")
		self.assertEqual(frappe.db.get_value("DSA Commission", c1, "outstanding_amount"), 9500.0)
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc("DSA Commission Ledger", frappe.get_all("DSA Commission Ledger", pluck="name")[0]).save()

	def test_missing_rule_does_not_create_commission(self):
		self.rule.is_active = 0; self.rule.save()
		_, san = self._advance_to_ready_for_disbursement()
		d = self._disburse(san, 100000, "U10")
		self.assertIsNone(commission.create_commission_for_disbursement(d.name))
