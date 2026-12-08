"""Static validation that needs no Frappe site: python scripts/validate_app.py"""
import ast, glob, json, os, re, sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "dsa_loan_management")
STANDARD = {"Customer", "Contact", "Employee", "Company", "Supplier", "Item", "Account", "Cost Center", "Mode of Payment", "Payment Entry",
			"Sales Invoice", "Purchase Invoice", "Journal Entry", "User", "DocType", "CRM Lead", "CRM Deal", "CRM Lead Source",
			"Sales Taxes and Charges Template", "Tax Withholding Category", "Purchase Invoice"}
errors, warnings = [], []
err = lambda m: errors.append(m)

docs = {}
for p in glob.glob(f"{ROOT}/dsa/doctype/*/*.json"):
	d = json.load(open(p)); docs[d["name"]] = (p, d)
names = set(docs)
print("doctypes:", len(docs))

for name, (p, d) in docs.items():
	fns = [f["fieldname"] for f in d["fields"]]
	if len(fns) != len(set(fns)): err(f"{name}: duplicate fieldnames")
	if set(d["field_order"]) != set(fns) or len(d["field_order"]) != len(fns): err(f"{name}: field_order mismatch")
	byname = {f["fieldname"]: f for f in d["fields"]}
	for f in d["fields"]:
		ft, o = f["fieldtype"], f.get("options")
		if ft in ("Link", "Table", "Table MultiSelect") and (not o or (o not in names and o not in STANDARD)):
			err(f"{name}.{f['fieldname']}: unknown link target {o}")
		if ft == "Table" and o in docs and not docs[o][1].get("istable"): err(f"{name}.{f['fieldname']}: {o} is not a child table")
		if ft == "Dynamic Link":
			t = byname.get(o)
			if not t or t["fieldtype"] != "Link" or t.get("options") != "DocType": err(f"{name}.{f['fieldname']}: bad dynamic link source {o}")
		if f.get("fetch_from"):
			src = f["fetch_from"].split(".")[0]
			if src not in byname or byname[src]["fieldtype"] not in ("Link", "Dynamic Link"):
				err(f"{name}.{f['fieldname']}: fetch_from source {src} is not a link")
			else:
				tgt = byname[src]["options"]; fld = f["fetch_from"].split(".")[1]
				if tgt in docs and fld not in [x["fieldname"] for x in docs[tgt][1]["fields"]] and fld != "name":
					err(f"{name}.{f['fieldname']}: fetch_from {f['fetch_from']} missing field")
		if f.get("reqd") and f.get("hidden") and not f.get("default"): warnings.append(f"{name}.{f['fieldname']}: reqd+hidden")
	if d.get("is_submittable") and "amended_from" not in byname: err(f"{name}: submittable without amended_from")
	if d.get("title_field") and d["title_field"] not in byname: err(f"{name}: title_field missing")
	for s in (d.get("search_fields") or "").split(","):
		if s.strip() and s.strip() not in byname: err(f"{name}: search field {s} missing")
	if d.get("istable") and d.get("permissions"): err(f"{name}: child with permissions")
	if not d.get("istable") and not d.get("permissions"): err(f"{name}: no permissions")
	pys = glob.glob(os.path.dirname(p) + "/*.py")
	if not any(x.endswith(os.path.basename(p)[:-5] + ".py") for x in pys): err(f"{name}: controller missing")
	# controller class name must match doctype
	cls = re.sub(r"[^A-Za-z0-9]", "", name)
	src = open(p[:-5] + ".py").read()
	if f"class {cls}(" not in src: err(f"{name}: controller class {cls} not found")

# roles in permissions exist in roles.py
sys.path.insert(0, os.path.join(ROOT, ".."))
src = open(f"{ROOT}/roles.py").read()
roles = set(re.findall(r'"([A-Z][A-Za-z ]+)"', src.split("DSA_ROLES = (")[1].split(")")[0]))
std_roles = {"System Manager", "Accounts Manager"}  # ERPNext standard roles
for name, (p, d) in docs.items():
	for perm in d.get("permissions", []):
		if perm["role"] not in roles | std_roles: err(f"{name}: unknown role {perm['role']}")

# python: compile + hook paths
funcs = {}
for p in glob.glob(f"{ROOT}/**/*.py", recursive=True):
	try:
		tree = ast.parse(open(p).read(), p)
	except SyntaxError as e:
		err(f"syntax {p}: {e}"); continue
	mod = os.path.relpath(p, os.path.join(ROOT, "..")).replace("/", ".")[:-3].replace(".__init__", "")
	funcs[mod] = {n.name for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
hooks_src = open(f"{ROOT}/hooks.py").read()
ns = {}; exec(hooks_src, ns)
paths = []
def collect(v):
	if isinstance(v, str) and v.startswith("dsa_loan_management."): paths.append(v)
	elif isinstance(v, dict): [collect(x) for x in v.values()]
	elif isinstance(v, (list, tuple)): [collect(x) for x in v]
for k, v in ns.items():
	if not k.startswith("_"): collect(v)
perm_src = open(f"{ROOT}/permissions.py").read()
for pth in paths:
	mod, fn = pth.rsplit(".", 1)
	if fn.startswith(("qc_", "hp_")) and mod.endswith("permissions"):
		dt = [n for n in ns["_scoped"] if "_" + n.lower().replace(" ", "_") == "_" + fn[3:]]
		if not dt or f'"{dt[0]}"' not in perm_src: err(f"hook {pth}: doctype not in permissions.SCOPED")
	elif fn not in funcs.get(mod, ()): err(f"hook path not found: {pth}")
for dt in ns["_scoped"]:
	if dt not in docs and dt not in STANDARD and dt not in ("Customer",): err(f"scoped doctype unknown {dt}")

# whitelisted/enqueued dotted strings and JS->API
for p in glob.glob(f"{ROOT}/**/*.py", recursive=True):
	for m in re.findall(r'"(dsa_loan_management\.[a-z_\.]+\.[a-z_]+)"', open(p).read()):
		mod, fn = m.rsplit(".", 1)
		if mod in funcs and fn not in funcs[mod]: err(f"{p}: dotted path {m} not found")
for p in glob.glob(f"{ROOT}/**/*.js", recursive=True):
	for m in re.findall(r'dsa_loan_management\.([a-z_\.]+)\.([a-z_]+)', open(p).read()):
		mod = "dsa_loan_management." + m[0]
		if mod in funcs and m[1] not in funcs[mod]: err(f"{p}: JS calls missing {mod}.{m[1]}")
	for m in re.findall(r'method: "([a-z_]+)"', open(p).read()):
		cls_file = p[:-3] + ".py"
		if os.path.exists(cls_file) and m not in funcs.get(os.path.relpath(cls_file, os.path.join(ROOT, "..")).replace("/", ".")[:-3], ()):
			err(f"{p}: doc method {m} not in controller")

# field names used in literal db calls against DSA doctypes (best effort)
pat = re.compile(r'frappe\.db\.(?:get_value|set_value)\(\s*"(DSA [A-Za-z ]+)"\s*,\s*(?:\{[^}]*\}|[^,]+)\s*,\s*(\[[^\]]*\]|"[a-z_0-9]+")')
for p in glob.glob(f"{ROOT}/**/*.py", recursive=True):
	for dt, spec in pat.findall(open(p).read()):
		if dt not in docs: err(f"{p}: unknown doctype {dt}"); continue
		have = {f["fieldname"] for f in docs[dt][1]["fields"]} | {"name", "owner", "creation", "modified", "docstatus", "idx", "modified_by"}
		for fld in re.findall(r'"([a-z_0-9]+)"', spec):
			if fld not in have: err(f"{p}: {dt} has no field {fld}")
# dict-literal db.set_value / filters fields
pat2 = re.compile(r'frappe\.db\.set_value\(\s*"(DSA [A-Za-z ]+)"\s*,\s*[^,]+,\s*\{([^}]*)\}')
for p in glob.glob(f"{ROOT}/**/*.py", recursive=True):
	for dt, body in pat2.findall(open(p).read()):
		if dt in docs:
			have = {f["fieldname"] for f in docs[dt][1]["fields"]} | {"status"}
			for fld in re.findall(r'"([a-z_0-9]+)"\s*:', body):
				if fld not in have: err(f"{p}: set_value {dt}.{fld} not a field")

print("warnings:", *warnings, sep="\n  ") if warnings else None
if errors:
	print("ERRORS:"); [print("  -", e) for e in errors]; sys.exit(1)
print("OK: static validation passed")


# ---- deeper check: self.<attr> in DocType controllers must be a field, a class method, or a Document attribute
DOC_ATTRS = {"name", "doctype", "owner", "creation", "modified", "modified_by", "docstatus", "idx", "flags", "meta", "is_new", "get", "set", "append",
			 "db_set", "save", "insert", "reload", "get_doc_before_save", "has_value_changed", "validate", "run_method", "update", "as_dict", "get_title",
			 "parent", "parenttype", "parentfield", "submit", "cancel", "delete", "db_insert", "load_from_db", "get_valid_dict", "_action", "__islocal",
			 "set_new_name", "check_permission", "add_comment", "get_formatted", "notify_update", "lock", "unlock", "__class__"}
deep = []
for name, (p, d) in docs.items():
	py = p[:-5] + ".py"
	tree = ast.parse(open(py).read())
	fields = {f["fieldname"] for f in d["fields"]}
	methods = {n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
	for node in ast.walk(tree):
		if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "self":
			if node.attr not in fields | methods | DOC_ATTRS:
				deep.append(f"{os.path.basename(py)}:{node.lineno} self.{node.attr}")
if deep:
	print("DEEP CHECK ERRORS:"); [print("  -", e) for e in deep]; sys.exit(1)
print("OK: controller attribute check passed")

# ---- child-row attribute check: `for it in self.<table>` -> it.<attr> must be a field of the child DocType
CHILD_OK = {"name", "idx", "parent", "parenttype", "parentfield", "get", "set", "db_set", "as_dict", "doctype", "update", "owner", "creation", "modified", "docstatus"}
bad = []
for name, (p, d) in docs.items():
	tables = {f["fieldname"]: f["options"] for f in d["fields"] if f["fieldtype"] == "Table"}
	tree = ast.parse(open(p[:-5] + ".py").read())
	for node in ast.walk(tree):
		if isinstance(node, ast.For) and isinstance(node.target, ast.Name):
			it = node.iter
			if isinstance(it, ast.Attribute) and isinstance(it.value, ast.Name) and it.value.id == "self" and it.attr in tables:
				cf = {f["fieldname"] for f in docs[tables[it.attr]][1]["fields"]}
				for sub in ast.walk(node):
					if isinstance(sub, ast.Attribute) and isinstance(sub.value, ast.Name) and sub.value.id == node.target.id and sub.attr not in cf | CHILD_OK:
						bad.append(f"{name}: {node.target.id}.{sub.attr} not a field of {tables[it.attr]}")
if bad:
	print("CHILD ROW ERRORS:"); [print("  -", e) for e in sorted(set(bad))]; sys.exit(1)
print("OK: child-row attribute check passed")
