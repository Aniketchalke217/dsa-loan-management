"""Additive patch of the three original DocType JSONs (idempotent)."""
import json, os, sys
sys.path.insert(0, os.path.dirname(__file__))
from generate_doctypes import F, PS, OWN, MGR, ALL_NEW_ROLES, MODIFIED, SEC, COL

BASE = os.path.join(os.path.dirname(__file__), "..", "dsa_loan_management", "dsa", "doctype")
NEW_MEMBERSHIP_ROLES = ["Owner", "Admin", "Manager", "Sales Executive", "Document Executive",
	"Loan Processing Executive", "Other", "Franchise Owner", "Franchise Manager", "Branch Manager",
	"Sales Manager", "Telecaller", "Verification Executive", "Credit Manager", "Credit Analyst",
	"Relationship Manager", "Legal Executive", "Technical Executive", "Accounts Executive", "Agent"]

def load(n):
	p = os.path.join(BASE, n, n + ".json")
	return p, json.load(open(p))

def add_fields(doc, after, fields):
	have = {f["fieldname"] for f in doc["fields"]}
	new = [f for f in fields if f["fieldname"] not in have]
	if not new: return
	order = doc["field_order"]
	idx = order.index(after) + 1 if after in order else len(order)
	order[idx:idx] = [f["fieldname"] for f in new]
	doc["fields"].extend(new)

def add_perms(doc, perms):
	have = {(p["role"], p.get("permlevel", 0)) for p in doc["permissions"]}
	doc["permissions"].extend(p for p in perms if (p["role"], p.get("permlevel", 0)) not in have)

def save(p, doc):
	doc["modified"] = MODIFIED
	json.dump(doc, open(p, "w"), indent=1, sort_keys=True); open(p, "a").write("\n")

p, d = load("dsa_entity")
add_fields(d, "company", [F("supplier", "ERPNext Supplier (for payouts)", "Link", "Supplier"),
    F("tax_withholding_category", "Tax Withholding Category (TDS)", "Link", "Tax Withholding Category")])
add_perms(d, PS(OWN, "rRe") + PS([r for r in ALL_NEW_ROLES if r not in OWN], "r") + PS(["DSA Staff"], "r"))
save(p, d)

p, d = load("dsa_organizational_unit")
add_fields(d, "unit_type", [
	F("business_model", "Business Model", "Select", ["", "DSA Owned & DSA Operated",
		"DSA Owned & Franchise Operated", "Franchise Owned & Franchise Operated"], "f"),
	F("business_owner", "Business Owner", "Link", "DSA Entity", "i", description="Defaults to DSA Entity when blank."),
	F("operating_entity", "Operating Entity", "Link", "DSA Entity", "i", description="Defaults to DSA Entity when blank."),
	F("commission_arrangement", "Commission Arrangement", "Select", ["", "Centralized", "Direct"]),
	F("branch_manager", "Manager", "Link", "Employee"),
])
add_perms(d, PS(OWN, "rwceRp") + PS([r for r in ALL_NEW_ROLES if r not in OWN], "r"))
save(p, d)

p, d = load("dsa_unit_membership")
for f in d["fields"]:
	if f["fieldname"] == "membership_role":
		f["options"] = "\n".join(NEW_MEMBERSHIP_ROLES)
add_perms(d, PS(OWN, "rwceRp") + PS(MGR, "r") + PS([r for r in ALL_NEW_ROLES if r not in OWN + MGR], "r"))
save(p, d)
print("patched")
