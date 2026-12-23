"""Provision opt-in ERPNext masters for companies already mapped in DSA Settings."""
import frappe


def provision():
	frappe.only_for("System Manager")
	settings = frappe.get_doc("DSA Settings")
	created = {"ledgers": 0, "templates": 0}
	for cfg in settings.accounting:
		company = cfg.company
		if frappe.db.get_value("Company", company, ["country", "default_currency"]) != ("India", "INR"):
			continue
		for side, root, parent in (("Sales", "Liability", "Duties and Taxes"), ("Purchase", "Asset", "Current Assets")):
			group = frappe.db.get_value("Account", dict(company=company, account_name=parent, is_group=1, root_type=root))
			if not group:
				frappe.throw(f"Missing {parent} group for {company}")
			ledgers = {}
			for key in ("CGST", "SGST", "IGST"):
				label = f"DSA {'Input' if side == 'Purchase' else 'Output'} {key}"
				account = frappe.db.get_value("Account", dict(company=company, account_name=label))
				if not account:
					account = frappe.get_doc(dict(doctype="Account", company=company, account_name=label,
						parent_account=group, account_type="Tax", is_group=0)).insert().name
					created["ledgers"] += 1
				if not frappe.db.exists("Account", dict(name=account, root_type=root, is_group=0, account_type="Tax", disabled=0)):
					frappe.throw(f"Review GST ledger {account}")
				ledgers[key] = account
			for scope, keys in (("Intrastate", ("CGST", "SGST")), ("Interstate", ("IGST",))):
				title = f"DSA {scope} GST 18%"
				dt = f"{side} Taxes and Charges Template"
				name = frappe.db.get_value(dt, dict(company=company, title=title))
				if not name:
					doc = frappe.new_doc(dt)
					doc.update(dict(company=company, title=title, is_default=0))
					for key in keys:
						tax = doc.append("taxes", dict(charge_type="On Net Total", account_head=ledgers[key],
							description=key, rate=18 / len(keys), cost_center=cfg.cost_center))
						if side == "Purchase":
							tax.update(dict(category="Total", add_deduct_tax="Add"))
					name = doc.insert().name
					created["templates"] += 1
				template = frappe.get_doc(dt, name)
				if template.disabled or template.is_default or [(t.account_head, t.rate) for t in template.taxes] != [
					(ledgers[k], 18 / len(keys)) for k in keys]:
					frappe.throw(f"Review {dt} {name}")
				cfg.set(f"{side.lower()}_{scope.lower()}_gst", name)
	settings.save()
	return created
