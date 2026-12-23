"""Multi-lender architecture, lender-specific documents, tranche rules. Needs a Frappe site (not executed in the build sandbox)."""
import frappe

from dsa_loan_management import checklist, workflow
from dsa_loan_management.tests import factory as fx
from dsa_loan_management.tests.compat import DSATestCase


class TestMultiLender(DSATestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.entity = fx.make_entity(); self.unit = fx.make_unit(self.entity)
		self.product = fx.make_product()
		self.X, self.Y, self.Z = fx.make_lender(), fx.make_lender(), fx.make_lender()
		self.lx, self.ly, self.lz = (fx.make_lender_product(l, self.product) for l in (self.X, self.Y, self.Z))
		self.customer = fx.make_customer(owner=self.entity.name)
		self.app = fx.make_application(self.unit, self.entity, self.product, self.customer)
		fx.approve_internally(self.app.name)

	def status(self, link):
		return frappe.db.get_value("DSA Application Bank Link", link.name, "status")

	def test_mixed_outcomes_are_preserved_independently(self):
		a, b, c = (fx.make_link(self.app, l, p) for l, p in ((self.X, self.lx), (self.Y, self.ly), (self.Z, self.lz)))
		for l in (a, b, c):
			fx.submit_link(l)
		a.reload(); a.raise_query("Need ITR")
		frappe.get_doc({"doctype": "DSA Loan Sanction", "bank_link": b.name, "sanction_reference": "SY", "sanction_date": frappe.utils.nowdate(),
						"sanctioned_amount": 1500000, "interest_rate": 8, "tenure_months": 240, "sanction_letter": fx.private_pdf("y")}).insert().submit()
		c.reload(); c.record_rejection("Policy")
		self.assertEqual(self.status(a), "Query Raised")
		self.assertEqual(self.status(b), "Sanctioned")
		self.assertEqual(self.status(c), "Rejected")
		app = frappe.get_doc("DSA Loan Application", self.app.name)
		self.assertEqual(app.status, "Sanctioned")  # derived: furthest live stage
		self.assertIn("Rejected", app.lender_summary)
		self.assertIn("Query Raised", app.lender_summary)

	def test_all_rejected_makes_parent_rejected_and_reopen_works(self):
		a = fx.make_link(self.app, self.X, self.lx); fx.submit_link(a); a.reload(); a.record_rejection("No")
		self.assertEqual(frappe.db.get_value("DSA Loan Application", self.app.name, "status"), "Rejected")
		b = fx.make_link(self.app, self.Y, self.ly); fx.submit_link(b)
		self.assertEqual(frappe.db.get_value("DSA Loan Application", self.app.name, "status"), "Lender Submission")

	def test_two_lenders_separate_sanctions_and_disbursements(self):
		a, b = fx.make_link(self.app, self.X, self.lx), fx.make_link(self.app, self.Y, self.ly)
		fx.submit_link(a); fx.submit_link(b)
		sa, sb = fx.sanction_to_ready(a, 1000000), fx.sanction_to_ready(b, 600000)
		fx.disburse(sa, 400000)
		fx.disburse(sb, 600000)
		self.assertEqual(frappe.db.get_value("DSA Application Bank Link", a.name, "disbursement_status"), "Partially Disbursed")
		self.assertEqual(frappe.db.get_value("DSA Application Bank Link", b.name, "disbursement_status"), "Fully Disbursed")
		app = frappe.get_doc("DSA Loan Application", self.app.name)
		self.assertEqual(app.disbursed_amount, 1000000)
		self.assertEqual(app.status, "Partially Disbursed")  # one accepted sanction still has balance
		with self.assertRaises(frappe.ValidationError):
			fx.disburse(sb, 1)  # no over-disbursement on B, A's balance is irrelevant
		fx.disburse(sa, 600000)
		self.assertEqual(frappe.db.get_value("DSA Loan Application", self.app.name, "status"), "Disbursed")

	def test_tranche_sequence_unique_and_never_reused(self):
		a = fx.make_link(self.app, self.X, self.lx); fx.submit_link(a); s = fx.sanction_to_ready(a, 1000000)
		d1, d2 = fx.disburse(s, 100000), fx.disburse(s, 100000)
		self.assertEqual((d1.tranche_no, d2.tranche_no), (1, 2))
		d2.reload(); d2.cancel()
		d3 = fx.disburse(s, 100000)
		self.assertEqual(d3.tranche_no, 3)
		self.assertEqual(len({frappe.db.get_value("DSA Loan Disbursement", d, "tranche_key") for d in (d1.name, d2.name, d3.name)}), 3)

	def test_positive_amount_and_agreement_required(self):
		a = fx.make_link(self.app, self.X, self.lx); fx.submit_link(a)
		san = frappe.get_doc({"doctype": "DSA Loan Sanction", "bank_link": a.name, "sanction_reference": "S", "sanction_date": frappe.utils.nowdate(),
							  "sanctioned_amount": 500000, "interest_rate": 8, "tenure_months": 120, "sanction_letter": fx.private_pdf("s")}).insert(); san.submit()
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc({"doctype": "DSA Loan Disbursement", "sanction": san.name, "amount": 1000}).insert()  # sanction not Accepted
		self.assertRaises(frappe.ValidationError, lambda: fx.disburse(fx.sanction_to_ready(fx.make_link(self.app, self.Y, self.ly), 1000), 0))

	def test_lender_branch_scheme_and_product_validated(self):
		self.X.append("branches", {"branch_name": "Pune", "is_active": 1}); self.X.save()
		fx.make_link(self.app, self.X, self.lx, lender_branch="Pune")
		with self.assertRaises(frappe.ValidationError):
			fx.make_link(self.app, self.Y, self.ly, lender_branch="Pune")  # branch belongs to X only
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc({"doctype": "DSA Application Bank Link", "application": self.app.name, "lender": self.X.name,
							"lender_loan_product": self.ly.name}).insert()  # product of another lender

	# ------------------------------------------------ lender-specific document checklists
	def test_independent_lender_checklists_and_reuse_without_sharing_verification(self):
		pan, salary, bank = (fx.make_doc_type(n) for n in ("PAN", "Salary Slip", "Bank Statement"))
		fx.make_rule(self.lx, pan); fx.make_rule(self.lx, salary)
		fx.make_rule(self.ly, pan); fx.make_rule(self.ly, salary); fx.make_rule(self.ly, bank)
		frappe.get_doc({"doctype": "DSA Loan Document", "application": self.app.name, "document_type": pan, "party_role": "Applicant",
						"party_name": "Test Applicant", "file": fx.private_pdf("pan"), "status": "Pending"}).insert()
		x, y = fx.make_link(self.app, self.X, self.lx), fx.make_link(self.app, self.Y, self.ly)
		rx = frappe.get_all("DSA Lender Submission Document", filters={"bank_link": x.name}, fields=["name", "document_type", "status", "file"])
		ry = frappe.get_all("DSA Lender Submission Document", filters={"bank_link": y.name}, fields=["name", "document_type", "status", "file"])
		self.assertEqual((len(rx), len(ry)), (2, 3))
		px = next(r for r in rx if r.document_type == pan); py = next(r for r in ry if r.document_type == pan)
		self.assertEqual(px.file, py.file)  # same physical file reused
		self.assertNotEqual(px.name, py.name)  # separate requirement records
		frappe.set_user("Administrator")
		frappe.db.set_value("DSA Lender Submission Document", px.name, "uploaded_by", fx.make_user("qa-"+fx.uid()+"@example.com", ["Document Executive"]).name)
		frappe.get_doc({"doctype": "DSA Document Verification", "application": self.app.name, "submission_document": px.name, "result": "Verified"}).insert()
		self.assertEqual(frappe.db.get_value("DSA Lender Submission Document", px.name, "status"), "Verified")
		self.assertEqual(frappe.db.get_value("DSA Lender Submission Document", py.name, "status"), "Uploaded")  # Y untouched
		self.assertEqual(frappe.db.get_value("DSA Loan Document", {"application": self.app.name, "document_type": pan}, "status"), "Uploaded")

	def test_rejected_document_resubmission_and_maker_checker(self):
		pan = fx.make_doc_type("PAN2")
		fx.make_rule(self.lx, pan)
		frappe.get_doc({"doctype": "DSA Loan Document", "application": self.app.name, "document_type": pan, "party_role": "Applicant",
						"party_name": "Test Applicant", "file": fx.private_pdf("p1")}).insert()
		x = fx.make_link(self.app, self.X, self.lx)
		sd = frappe.get_doc("DSA Lender Submission Document", {"bank_link": x.name, "document_type": pan})
		frappe.db.set_value(sd.doctype, sd.name, "uploaded_by", fx.make_user("qa-"+fx.uid()+"@example.com", ["Document Executive"]).name)
		with self.assertRaises(frappe.ValidationError):  # cannot be verified by editing status directly
			d = frappe.get_doc(sd.doctype, sd.name); d.status = "Verified"; d.save()
		frappe.get_doc({"doctype": "DSA Document Verification", "application": self.app.name, "submission_document": sd.name,
						"result": "Rejected", "remarks": "blurry"}).insert()
		sd.reload(); self.assertEqual(sd.status, "Rejected")
		sd.file = fx.private_pdf("p2"); sd.save()
		sd.reload(); self.assertEqual((sd.status, sd.attempt_no), ("Uploaded", 2))
		# maker-checker: the uploader may not verify
		checker, _, _ = fx.make_member(self.unit, self.entity, "Other", ["Verification Executive"])
		frappe.db.set_value(sd.doctype, sd.name, "uploaded_by", checker)
		frappe.db.set_single_value("DSA Settings", "allow_self_verification", 0)
		frappe.set_user(checker)
		try:
			with self.assertRaisesRegex(frappe.PermissionError, "uploader"):
				frappe.get_doc({"doctype": "DSA Document Verification", "application": self.app.name, "submission_document": sd.name, "result": "Verified"}).insert()
		finally:
			frappe.set_user("Administrator")

	def test_lender_requires_its_own_verified_documents_before_submission(self):
		pan = fx.make_doc_type("PAN3"); fx.make_rule(self.lx, pan)
		x = fx.make_link(self.app, self.X, self.lx)
		with self.assertRaises(frappe.ValidationError):
			x.submit_to_lender()
		self.assertTrue(checklist.lender_documents_ready(x.name))

	def test_rule_effective_dates_and_inactive_rules_respected(self):
		d1, d2 = fx.make_doc_type("Old"), fx.make_doc_type("Inactive")
		fx.make_rule(self.lx, d1, effective_to="2000-01-01")
		fx.make_rule(self.lx, d2, is_active=0)
		x = fx.make_link(self.app, self.X, self.lx)
		types = {r.document_type for r in frappe.get_all("DSA Lender Submission Document", filters={"bank_link": x.name}, fields=["document_type"])}
		self.assertNotIn(d1, types); self.assertNotIn(d2, types)
