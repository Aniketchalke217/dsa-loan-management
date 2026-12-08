"""Organisation: entities, staff (Employee + User + roles), units, memberships, teams, agents, suppliers."""
from __future__ import annotations

import frappe

from . import core
from .core import PASSWORD, REPORT, ago, guarded, make, make_contact, mobile
from dsa_loan_management.roles import ROLE_PROFILES

# key -> (name, type, domain, owner (first, last), supplier name)
ENTITIES = {
	"E1": ("Sahyadri Finserv Advisors Pvt Ltd", "DSA", "sahyadrifinserv.example", ("Anil", "Kulkarni")),
	"E2": ("Western Ghats Mortgage Advisors LLP", "DSA", "westernghats-mortgage.example", ("Nitin", "Raut")),
	"F1": ("Deccan Loan Point", "Franchise", "deccanloanpoint.example", ("Sanjay", "Gokhale")),
	"F2": ("Grihalaxmi Finance Solutions", "Franchise", "grihalaxmifin.example", ("Swati", "Kothari")),
	"F3": ("Homeserve Loan Associates", "Franchise", "homeserveloans.example", ("Jayesh", "Bhoir")),
	"F4": ("Navi Mumbai Property Finance Hub", "Franchise", "nmpfhub.example", ("Rekha", "Mhatre")),
	"F5": ("Vidarbha Loan Mitra", "Franchise", "vidarbhaloanmitra.example", ("Prashant", "Zade")),
	"F6": ("Marathwada Finserve Partners", "Franchise", "marathwadafinserve.example", ("Vaishali", "Kendre")),
	"F7": ("Kolhapur Awaas Advisors", "Franchise", "kolhapurawaas.example", ("Sagar", "Mane")),
	"F8": ("Surat Mortgage Connect", "Franchise", "suratmortgage.example", ("Hiral", "Desai")),
}

# unit key -> (name, entity, type, parent unit key, owner entity, operating entity, arrangement, city, state, pin, address)
UNITS = {
	"HO": ("Sahyadri Head Office \u2013 Andheri East", "E1", "Head Office", None, "E1", "E1", "Centralized", "Mumbai", "Maharashtra", "400093", "Unit 504, Crescent Business Park, Sakinaka, Andheri East"),
	"THN": ("Thane Branch \u2013 Naupada", "E1", "Branch", "HO", "E1", "E1", "Centralized", "Thane", "Maharashtra", "400602", "Shop 7, Shreeji Arcade, Gokhale Road, Naupada"),
	"PUN": ("Pune Branch \u2013 Kothrud", "E1", "Branch", "HO", "E1", "E1", "Centralized", "Pune", "Maharashtra", "411038", "2nd Floor, Karve Corner Chambers, Karve Road, Kothrud"),
	"NSK": ("Nashik Branch \u2013 College Road", "E1", "Branch", "HO", "E1", "E1", "Centralized", "Nashik", "Maharashtra", "422005", "Office 12, Trimurti Complex, College Road"),
	"FR1": ("Deccan Loan Point \u2013 Pune (Franchise)", "E1", "Franchise", "PUN", "E1", "F1", "Centralized", "Pune", "Maharashtra", "411028", "Shop 3, Magarpatta Road, Hadapsar"),
	"FR2": ("Grihalaxmi Finance \u2013 Nashik Road (Franchise)", "E1", "Franchise", "NSK", "E1", "F2", "Direct", "Nashik", "Maharashtra", "422101", "Gala 5, Jail Road, Nashik Road"),
	"FR3": ("Homeserve Associates \u2013 Kalyan (Franchise)", "E1", "Franchise", "THN", "E1", "F3", "Centralized", "Kalyan", "Maharashtra", "421301", "Office 21, Lal Chowki, Kalyan West"),
	"FR4": ("Navi Mumbai Property Finance Hub \u2013 Vashi (Franchise)", "E1", "Franchise", "HO", "E1", "F4", "Direct", "Navi Mumbai", "Maharashtra", "400703", "Sector 17, Vashi Plaza, Vashi"),
	"NGP": ("Western Ghats Mortgage \u2013 Nagpur HO", "E2", "Head Office", None, "E2", "E2", "Centralized", "Nagpur", "Maharashtra", "440010", "3rd Floor, Dharampeth Extension, Ramdaspeth"),
	"AMR": ("Western Ghats Mortgage \u2013 Amravati Branch", "E2", "Branch", "NGP", "E2", "E2", "Centralized", "Amravati", "Maharashtra", "444601", "Rajkamal Chowk, Amravati"),
	"VID": ("Vidarbha Loan Mitra \u2013 Dhantoli", "F5", "Head Office", None, "F5", "F5", "Centralized", "Nagpur", "Maharashtra", "440012", "Dhantoli Main Road, Nagpur"),
	"MAR": ("Marathwada Finserve \u2013 Chh. Sambhajinagar", "F6", "Head Office", None, "F6", "F6", "Centralized", "Chhatrapati Sambhajinagar", "Maharashtra", "431001", "Jalna Road, Cidco, Chh. Sambhajinagar"),
	"JLN": ("Marathwada Finserve \u2013 Jalna Desk", "F6", "Branch", "MAR", "F6", "F6", "Centralized", "Jalna", "Maharashtra", "431203", "Station Road, Jalna"),
	"KOP": ("Kolhapur Awaas Advisors \u2013 Rajarampuri", "F7", "Head Office", None, "F7", "F7", "Centralized", "Kolhapur", "Maharashtra", "416008", "9th Lane, Rajarampuri, Kolhapur"),
	"SRT": ("Surat Mortgage Connect \u2013 Adajan", "F8", "Head Office", None, "F8", "F8", "Direct", "Surat", "Gujarat", "395009", "Canal Road, Adajan, Surat"),
	"NVS": ("Surat Mortgage Connect \u2013 Navsari Desk", "F8", "Branch", "SRT", "F8", "F8", "Direct", "Navsari", "Gujarat", "396445", "Station Road, Navsari"),
}
UNIT_MANAGER = {"HO": "anil", "THN": "mahesh", "PUN": "ashwini", "NSK": "dinesh", "FR1": "yogesh", "FR2": "swati", "FR3": "jayesh", "FR4": "rekha",
				"NGP": "nitin", "AMR": "sachin", "VID": "prashant", "MAR": "vaishali", "JLN": "anand", "KOP": "sagar", "SRT": "hiral", "NVS": "jignesh"}

# key, first, last, gender, dob, joined, designation, DSA role(s), unit, membership role, entity
_S = "Sales Executive"
ROSTER = [
	("anil", "Anil", "Kulkarni", "Male", "1972-03-14", "2012-04-02", "Managing Director", ["DSA Owner", "Accounts Manager"], "HO", "Owner", "E1"),
	("sunita", "Sunita", "Phadnis", "Female", "1981-09-02", "2014-06-16", "Operations Head", ["DSA Admin", "DSA Organization Manager", "Accounts User"], "HO", "Admin", "E1"),
	("rajesh", "Rajesh", "Iyer", "Male", "1976-11-21", "2015-01-05", "Chief Credit Officer", ["Credit Manager"], "HO", "Credit Manager", "E1"),
	("meera", "Meera", "Nambiar", "Female", "1989-05-30", "2018-07-09", "Credit Analyst", ["Credit Analyst"], "HO", "Credit Analyst", "E1"),
	("farhan", "Farhan", "Qureshi", "Male", "1987-02-17", "2017-10-03", "Senior Accounts Executive", ["Accounts Executive"], "HO", "Accounts Executive", "E1"),
	("kavita", "Kavita", "Joshi", "Female", "1979-12-08", "2013-08-12", "Finance Manager", ["Accounts Manager", "Accounts Executive"], "HO", "Accounts Executive", "E1"),
	("prakash", "Prakash", "Naik", "Male", "1974-07-25", "2016-03-21", "Legal Officer", ["Legal Executive"], "HO", "Legal Executive", "E1"),
	("siddharth", "Siddharth", "Rane", "Male", "1990-01-19", "2019-02-11", "Technical Valuation Officer", ["Technical Executive"], "HO", "Technical Executive", "E1"),
	("neha", "Neha", "Deshpande", "Female", "1992-08-04", "2019-11-18", "Verification Executive", ["Verification Executive"], "HO", "Verification Executive", "E1"),
	("imran", "Imran", "Shaikh", "Male", "1993-04-12", "2020-06-01", "Documentation Executive", ["Document Executive"], "HO", "Document Executive", "E1"),
	("pooja", "Pooja", "Bhandari", "Female", "1991-10-27", "2019-04-15", "Loan Processing Executive", ["Loan Processing Executive"], "HO", "Loan Processing Executive", "E1"),
	("vikram", "Vikram", "Salunkhe", "Male", "1994-06-09", "2021-01-11", "Loan Processing Executive", ["Loan Processing Executive"], "HO", "Loan Processing Executive", "E1"),
	("mahesh", "Mahesh", "Gaikwad", "Male", "1978-02-23", "2014-09-01", "Branch Manager", ["Branch Manager"], "THN", "Branch Manager", "E1"),
	("deepa", "Deepa", "Menon", "Female", "1985-06-15", "2016-12-05", "Sales Manager", ["Sales Manager"], "THN", "Sales Manager", "E1"),
	("rohit", "Rohit", "Jadhav", "Male", "1993-03-03", "2020-02-17", "Sales Executive", [_S], "THN", "Sales Executive", "E1"),
	("tanvi", "Tanvi", "Kamat", "Female", "1995-09-18", "2021-07-26", "Sales Executive", [_S], "THN", "Sales Executive", "E1"),
	("priyanka", "Priyanka", "Shinde", "Female", "1997-01-29", "2022-03-14", "Telecaller", ["Telecaller"], "THN", "Telecaller", "E1"),
	("sandeep", "Sandeep", "Chavan", "Male", "1988-11-11", "2018-05-21", "Relationship Manager", ["Relationship Manager"], "THN", "Relationship Manager", "E1"),
	("ashwini", "Ashwini", "Kale", "Female", "1980-04-06", "2015-08-10", "Branch Manager", ["Branch Manager"], "PUN", "Branch Manager", "E1"),
	("omkar", "Omkar", "Patil", "Male", "1992-12-01", "2019-09-02", "Sales Executive", [_S], "PUN", "Sales Executive", "E1"),
	("shruti", "Shruti", "Phadke", "Female", "1994-07-14", "2021-02-08", "Sales Executive", [_S], "PUN", "Sales Executive", "E1"),
	("rutuja", "Rutuja", "More", "Female", "1998-05-22", "2023-01-09", "Telecaller", ["Telecaller"], "PUN", "Telecaller", "E1"),
	("gaurav", "Gaurav", "Deshmukh", "Male", "1987-08-31", "2017-06-12", "Relationship Manager", ["Relationship Manager"], "PUN", "Relationship Manager", "E1"),
	("dinesh", "Dinesh", "Wagh", "Male", "1977-10-10", "2015-03-02", "Branch Manager", ["Branch Manager"], "NSK", "Branch Manager", "E1"),
	("harshad", "Harshad", "Bhosale", "Male", "1991-01-07", "2019-08-19", "Sales Executive", [_S], "NSK", "Sales Executive", "E1"),
	("komal", "Komal", "Thorat", "Female", "1998-03-25", "2023-04-03", "Telecaller", ["Telecaller"], "NSK", "Telecaller", "E1"),
	("yogesh", "Yogesh", "Londhe", "Male", "1983-09-13", "2020-01-06", "Franchise Manager", ["Franchise Manager"], "FR1", "Franchise Manager", "E1"),
	("amit", "Amit", "Sathe", "Male", "1992-02-02", "2021-05-17", "Sales Executive", [_S], "FR1", "Sales Executive", "E1"),
	("swati", "Swati", "Kothari", "Female", "1984-12-19", "2020-09-14", "Franchise Manager", ["Franchise Manager"], "FR2", "Franchise Manager", "E1"),
	("pratik", "Pratik", "Dhumal", "Male", "1995-06-26", "2022-02-07", "Sales Executive", [_S], "FR2", "Sales Executive", "E1"),
	("jayesh", "Jayesh", "Bhoir", "Male", "1981-05-05", "2020-11-02", "Franchise Manager", ["Franchise Manager"], "FR3", "Franchise Manager", "E1"),
	("rekha", "Rekha", "Mhatre", "Female", "1982-01-16", "2021-03-01", "Franchise Manager", ["Franchise Manager"], "FR4", "Franchise Manager", "E1"),
	("tushar", "Tushar", "Koli", "Male", "1993-10-04", "2022-06-20", "Sales Executive", [_S], "FR4", "Sales Executive", "E1"),
	("nitin", "Nitin", "Raut", "Male", "1975-08-08", "2016-04-04", "Managing Partner", ["DSA Owner", "Accounts Manager"], "NGP", "Owner", "E2"),
	("aarti", "Aarti", "Wankhede", "Female", "1983-03-28", "2017-07-03", "Credit Manager", ["Credit Manager"], "NGP", "Credit Manager", "E2"),
	("mangesh", "Mangesh", "Tidke", "Male", "1990-09-21", "2019-01-14", "Processing & Documentation Executive",
	 ["Document Executive", "Verification Executive", "Loan Processing Executive", "Legal Executive"], "NGP", "Loan Processing Executive", "E2"),
	("pranav", "Pranav", "Bhoyar", "Male", "1993-12-12", "2020-10-05", "Sales Executive", [_S], "NGP", "Sales Executive", "E2"),
	("rupali", "Rupali", "Meshram", "Female", "1994-04-17", "2021-08-23", "Sales Executive", [_S], "NGP", "Sales Executive", "E2"),
	("ankita", "Ankita", "Dahake", "Female", "1998-11-02", "2023-02-13", "Telecaller", ["Telecaller"], "NGP", "Telecaller", "E2"),
	("sachin", "Sachin", "Gawande", "Male", "1982-06-06", "2018-03-12", "Branch Manager", ["Branch Manager"], "AMR", "Branch Manager", "E2"),
	("prashant", "Prashant", "Zade", "Male", "1979-02-14", "2019-05-06", "Proprietor", ["Franchise Owner"], "VID", "Franchise Owner", "F5"),
	("nilesh", "Nilesh", "Ingole", "Male", "1991-07-30", "2020-08-24", "Sales Executive", [_S], "VID", "Sales Executive", "F5"),
	("vaishali", "Vaishali", "Kendre", "Female", "1984-10-18", "2019-10-07", "Proprietor", ["Franchise Owner"], "MAR", "Franchise Owner", "F6"),
	("anand", "Anand", "Pawar", "Male", "1992-05-09", "2021-04-12", "Sales Executive", [_S], "JLN", "Sales Executive", "F6"),
	("sagar", "Sagar", "Mane", "Male", "1980-12-24", "2020-03-02", "Proprietor", ["Franchise Owner"], "KOP", "Franchise Owner", "F7"),
	("ketaki", "Ketaki", "Sutar", "Female", "1995-02-11", "2022-09-05", "Sales Executive", [_S], "KOP", "Sales Executive", "F7"),
	("hiral", "Hiral", "Desai", "Female", "1983-07-07", "2019-12-02", "Proprietor", ["Franchise Owner"], "SRT", "Franchise Owner", "F8"),
	("jignesh", "Jignesh", "Patel", "Male", "1990-04-20", "2021-06-14", "Sales Executive", [_S], "NVS", "Sales Executive", "F8"),
]
PERSON = {r[0]: r for r in ROSTER}

TEAMS = [  # name, unit, lead, members
	("Thane Sales \u2013 Team Alpha", "THN", "deepa", ["rohit", "tanvi"]), ("Thane Telecalling Pod", "THN", "sandeep", ["priyanka"]),
	("Pune Sales \u2013 Kothrud Team", "PUN", "ashwini", ["omkar", "shruti", "gaurav"]), ("Pune Telecalling Desk", "PUN", "gaurav", ["rutuja"]),
	("Nashik Sales Team", "NSK", "dinesh", ["harshad", "komal"]), ("HO Credit Desk", "HO", "rajesh", ["meera", "neha"]),
	("HO Documentation & KYC", "HO", "imran", ["neha"]), ("HO Loan Processing", "HO", "pooja", ["vikram"]),
	("HO Accounts & Settlements", "HO", "kavita", ["farhan"]), ("Deccan Franchise Team", "FR1", "yogesh", ["amit"]),
	("Grihalaxmi Franchise Team", "FR2", "swati", ["pratik"]), ("Nagpur Sales Team", "NGP", "nitin", ["pranav", "rupali", "ankita"]),
	("Marathwada Partner Team", "MAR", "vaishali", []),
]
# agent name, unit, mobile seed, user?, specialisation
AGENTS = [
	("Rajendra Kamble", "THN", True), ("Sunil Yadav", "THN", False), ("Madhuri Gokhale", "PUN", True), ("Faisal Ansari", "PUN", False),
	("Vandana Deshpande", "NSK", False), ("Prakash Waghmare", "HO", True), ("Mohan Rathod", "NGP", False), ("Pallavi Bansod", "NGP", True),
	("Ritesh Shah", "SRT", False), ("Sheetal Patwardhan", "KOP", False), ("Abdul Rahim Mulla", "FR3", False), ("Kishor Sonawane", "FR2", False),
]


def email_of(key):
	p = PERSON[key]
	return f"{p[1]}.{p[2]}@{ENTITIES[p[10]][2]}".lower()


def _roles(dsa_roles):
	out = []
	for r in dsa_roles:
		out += list(ROLE_PROFILES.get("DSA " + r, [r])) if ("DSA " + r) in ROLE_PROFILES else [r, "Employee"]
	if "Employee" not in out:
		out.append("Employee")
	return [r for r in dict.fromkeys(out) if frappe.db.exists("Role", r)]


def _upsert_user(email, first, last, roles, password):
	if frappe.db.exists("User", email):
		u = frappe.get_doc("User", email)
		have = {r.role for r in u.roles}
		for r in roles:
			if r not in have:
				u.append("roles", {"role": r})
		u.save(ignore_permissions=True)
		REPORT.skip("User")
		return email
	frappe.get_doc({"doctype": "User", "email": email, "first_name": first, "last_name": last, "enabled": 1, "send_welcome_email": 0,
					"new_password": password, "time_zone": "Asia/Kolkata", "roles": [{"role": r} for r in roles]}).insert(ignore_permissions=True)
	REPORT.made("User")
	return email


# ------------------------------------------------------------------ entities
def seed_entities(company):
	for key, (name, etype, domain, owner) in ENTITIES.items():
		company_entity = None
		if key == "E1":
			rows = frappe.db.sql("select name from `tabDSA Entity` where company=%s limit 1", company)
			company_entity = rows[0][0] if rows else None
		if key == "E1" and not company_entity:
			company_entity = frappe.db.get_value("DSA Entity", {"company": ("is", "set")}, "name")
		existing = company_entity or frappe.db.get_value("DSA Entity", {"entity_name": name}, "name")
		if existing:
			REPORT.skip("DSA Entity")
		else:
			contact = make_contact(owner[0], owner[1], mobile(f"ent:{key}"), f"{owner[0]}.{owner[1]}@{domain}".lower(),
								   "Proprietor" if etype == "Franchise" else "Managing Director", name)
			values = {"entity_name": name, "entity_type": etype, "status": "Active", "primary_contact": contact}
			if key == "E1":
				values["company"] = company
			else:
				values["company"] = ""
			existing = make("DSA Entity", values, key={"entity_name": name})

		if etype == "Franchise":
			with guarded(f"supplier {name}"):
				group = frappe.db.get_value("Supplier Group", "Services") or frappe.db.get_value(
					"Supplier Group", {"is_group": 0}, "name"
				)
				supplier = make("Supplier", {
					"supplier_name": name, "supplier_group": group, "supplier_type": "Company", "country": "India"
				}, key={"supplier_name": name})
				if not frappe.db.get_value("DSA Entity", existing, "supplier"):
					core.setv("DSA Entity", existing, {"supplier": supplier})

def entity(key):
    if key == "E1":
        company = (
            frappe.db.get_single_value("DSA Settings", "default_company")
            or core.default_company()
        )
        existing = frappe.db.get_value(
            "DSA Entity", {"company": company}, "name"
        )
        if existing:
            return existing

    return frappe.db.get_value(
        "DSA Entity", {"entity_name": ENTITIES[key][0]}, "name"
    )

# ------------------------------------------------------------------ staff
def seed_staff(company, password):
	desig = {r[6] for r in ROSTER}
	for d in sorted(desig):
		core.ensure_link("Designation", "designation_name", d)
	for key, first, last, gender, dob, doj, dsg, roles, unit, mrole, ent in ROSTER:
		with guarded(f"staff {key}"):
			email = email_of(key)
			_upsert_user(email, first, last, _roles(roles), password)
			if frappe.db.exists("Employee", {"user_id": email}):
				REPORT.skip("Employee")
				continue
			frappe.get_doc({"doctype": "Employee", "first_name": first, "last_name": last, "gender": gender, "date_of_birth": dob,
							"date_of_joining": doj, "company": company, "status": "Active", "designation": dsg, "user_id": email,
							"company_email": email, "cell_number": mobile(f"emp:{key}"), "create_user_permission": 0}).insert(ignore_permissions=True)
			REPORT.made("Employee")
	# a former employee, kept for history (inactive membership)
	with guarded("former employee"):
		if not frappe.db.exists("Employee", {"first_name": "Mandar", "last_name": "Kelkar"}):
			frappe.get_doc({"doctype": "Employee", "first_name": "Mandar", "last_name": "Kelkar", "gender": "Male", "date_of_birth": "1990-05-16",
							"date_of_joining": "2019-03-04", "relieving_date": ago(95), "company": company, "status": "Left", "designation": "Sales Executive",
							"cell_number": mobile("emp:mandar"), "create_user_permission": 0}).insert(ignore_permissions=True)
			REPORT.made("Employee")


def emp_of(key):
	return frappe.db.get_value("Employee", {"user_id": email_of(key)}, "name")


# ------------------------------------------------------------------ units
def seed_units():
	for ukey, (name, ent, utype, parent, owner, op, arr, city, state, pin, addr) in UNITS.items():
		with guarded(f"unit {ukey}"):
			mgr = UNIT_MANAGER[ukey]
			person = PERSON.get(mgr)
			contact = make_contact(person[1], person[2], mobile(f"emp:{mgr}"), email_of(mgr), person[6],
								   ENTITIES[person[10]][0]) if person else None
			values = {
				"unit_name": name, "entity": entity(ent), "unit_type": utype, "status": "Active",
				"address": f"{addr}, {city}", "city": city, "state": state, "pincode": pin,
				"contact_person": contact, "contact_number": mobile(f"unit:{ukey}"),
				"email": f"{ukey.lower()}@{ENTITIES[ent][2]}", "business_owner": entity(owner),
				"operating_entity": entity(op), "commission_arrangement": arr, "branch_manager": emp_of(mgr),
			}
			if parent:
				values["parent_unit"] = unit(parent)
			if not values["entity"] or not values["business_owner"] or not values["operating_entity"]:
				frappe.throw(f"Unit {name} is missing a required entity reference.")

			existing = unit(ukey)
			if existing:
				doc = frappe.get_doc("DSA Organizational Unit", existing)
				changed = False
				for field in ("business_owner", "operating_entity", "commission_arrangement", "branch_manager",
							  "contact_person", "contact_number", "email", "address", "city", "state", "pincode",
							  "parent_unit"):
					if not doc.get(field) and values.get(field):
						doc.set(field, values[field])
						if field in ("business_owner", "operating_entity"):
							doc.business_model = None
						changed = True
				if changed:
					doc.save(ignore_permissions=True)
				REPORT.skip("DSA Organizational Unit")
				continue

			make("DSA Organizational Unit", values)

def unit(key):
	if key == "HO":
		existing_unit = frappe.db.get_value(
			"DSA Organizational Unit", {"entity": entity("E1"), "unit_name": "Head Office"}, "name"
		)
		if existing_unit:
			return existing_unit
	return frappe.db.get_value("DSA Organizational Unit", {"unit_name": UNITS[key][0]}, "name")

# ------------------------------------------------------------------ memberships & teams
def seed_memberships():
	for key, first, last, gender, dob, doj, dsg, roles, ukey, mrole, ent in ROSTER:
		with guarded(f"membership {key}"):
			e = emp_of(key)
			make("DSA Unit Membership", {"employee": e, "entity": entity(ent), "organizational_unit": unit(ukey), "membership_role": mrole,
										 "is_primary": 1, "status": "Active", "start_date": doj,
										 "remarks": f"{dsg}"}, key={"employee": e, "organizational_unit": unit(ukey), "status": "Active"})
	extras = [("rajesh", "THN", "Credit Manager"), ("rajesh", "PUN", "Credit Manager"), ("pooja", "THN", "Loan Processing Executive"),
			  ("pooja", "NSK", "Loan Processing Executive")]
	for key, ukey, mrole in extras:
		with guarded(f"membership extra {key} {ukey}"):
			e = emp_of(key)
			make("DSA Unit Membership", {"employee": e, "entity": entity(PERSON[key][10]), "organizational_unit": unit(ukey), "membership_role": mrole,
										 "is_primary": 0, "status": "Active", "start_date": ago(300), "remarks": "Branch coverage"},
				 key={"employee": e, "organizational_unit": unit(ukey), "status": "Active"})
	with guarded("membership former"):
		e = frappe.db.get_value("Employee", {"first_name": "Mandar", "last_name": "Kelkar"}, "name")
		make("DSA Unit Membership", {"employee": e, "entity": entity("E1"), "organizational_unit": unit("PUN"), "membership_role": "Sales Executive",
									 "is_primary": 0, "status": "Inactive", "start_date": "2019-03-04", "end_date": ago(95),
									 "remarks": "Resigned; handed over open files to Omkar Patil"},
			 key={"employee": e, "organizational_unit": unit("PUN")})


def seed_teams():
	for name, ukey, lead, members in TEAMS:
		with guarded(f"team {name}"):
			ent = entity(UNITS[ukey][1])
			rows = [{"employee": emp_of(m), "team_role": "Member"} for m in members if m != lead]
			rows.insert(0, {"employee": emp_of(lead), "team_role": "Lead"})
			make("DSA Team", {"team_name": name, "entity": ent, "organizational_unit": unit(ukey), "team_lead": emp_of(lead), "status": "Active",
							  "members": rows}, key={"team_name": name})


# ------------------------------------------------------------------ agents
def seed_agents(password):
	grp = frappe.db.get_value("Supplier Group", "Services") or frappe.db.get_value("Supplier Group", {"is_group": 0}, "name")
	for name, ukey, with_user in AGENTS:
		with guarded(f"agent {name}"):
			first, last = name.split(" ", 1)[0], name.split(" ", 1)[1]
			ent = entity(UNITS[ukey][1])
			user = None
			email = f"{first}.{last.replace(' ', '')}@agents.sahyadrifinserv.example".lower()
			if with_user:
				user = _upsert_user(email, first, last, [r for r in ("DSA Agent", "Employee") if frappe.db.exists("Role", r)][:1], password)
			sup = make("Supplier", {"supplier_name": f"{name} (Agent)", "supplier_group": grp, "supplier_type": "Individual", "country": "India"},
					   key={"supplier_name": f"{name} (Agent)"})
			make("DSA Agent", {"agent_name": name, "user": user, "entity": ent, "organizational_unit": unit(ukey), "status": "Active",
							   "mobile_no": mobile(f"agent:{name}"), "email_id": email, "supplier": sup}, key={"agent_name": name})


def agent(name):
	return frappe.db.get_value("DSA Agent", {"agent_name": name}, "name")
