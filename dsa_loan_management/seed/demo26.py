"""DSA26 isolated-site scenarios. Each case and each accounting step commits independently."""
from collections import Counter
from copy import deepcopy
import traceback

import frappe
from frappe.utils import nowdate
from dsa_loan_management import api, commission
from . import core, crm, org, pipeline

TAG = "DSA26"
APP = "DSA Loan Application"
COM = "DSA Commission"


def scenario(i):
    pool = pipeline.SCENARIOS
    funded = [s for s in pool if any(l["to"] == "disbursed" for l in s["links"])]
    if i <= 32:
        sc = deepcopy(funded[(i-1) % len(funded)])
        sc["age"] = 115 + i
        sc["amt"] += 10000 * ((i-1)//len(funded))
        if i % 4 == 1:
            sc["query_demo"] = True
    elif i in (67,68):
        stage = "on_hold" if i == 67 else "cancelled"
        sc = deepcopy(next(s for s in pool if s["stage"] == stage))
    else:
        sc = deepcopy(pool[(i-33) % len(pool)])
    first = "Aditi Rohan Kavya Ishan Neha Arjun Mira Varun Ananya Nikhil Riya Nitin".split()[(i-1)%12]
    last = "Bhave Kale More Gokhale Kulkarni Naik".split()[(i-1)//12]
    sc.update(key=f"D{2600+i}", n=f"{first} {last}", emp=f"Demo Sahya {TAG} Services {i%7+1}",
              co=None, gr=None, demo=True, email=f"case{i:03}@dsa26.example.invalid", mobile=f"000026{i:04}")
    sc["purpose"] = f"{TAG}-{i:03} | {sc['purpose']}"
    if i in (42,44):
        # These loan sizes require the original joint-income scenarios.
        sc["co"] = dict(pool[i-33]["co"], n="Asha Naik" if i==42 else "Nilesh Kale", emp=TAG+" Demo Care Services")
    if not sc.get("agent"):
        sc["agent"] = next((name for name,u,_ in org.AGENTS if u == sc["unit"]),None)
    return sc


def application(i):
    sc = scenario(i)
    lead = frappe.db.get_value("CRM Lead", {"email":sc["email"]}, ["name","mobile_no"], as_dict=True)
    if lead:
        if lead.mobile_no != sc["mobile"]:
            raise ValueError("Dataset collision")
        if 49 <= i <= 66:
            return
        existing = frappe.db.get_value(APP, {"crm_lead":lead.name}, ["name","purpose"], as_dict=True)
        if not existing or not (existing.purpose or "").startswith(f"{TAG}-{i:03} |"):
            raise ValueError("Incomplete case or mismatched identifier")
        return existing.name
    if frappe.db.exists("CRM Lead", {"mobile_no":sc["mobile"]}) or pipeline.customers.find_duplicates(sc["mobile"], None, sc["email"]):
        raise ValueError("Synthetic identifier collision")
    if 49 <= i <= 66:
        first,last = sc["n"].split()
        if not crm.create_lead(first,last,sc["email"],sc["mobile"],sc["unit"],sc["by"],sc["src"],"Contacted",age=i-48):
            raise ValueError("Lead creation failed")
        return
    sc["deal"] = sc["deal"] or "Proposal/Price Quote"
    pipeline.build(sc)
    app = frappe.get_doc(APP, {"crm_lead":frappe.db.get_value("CRM Lead",{"email":sc["email"]})})
    team = frappe.db.get_value("DSA Team",{"organizational_unit":app.assigned_unit},"name")
    if team:
        app.assigned_team = team
        app.save()
    if i == 32:
        disb = frappe.db.get_value("DSA Loan Disbursement",{"application":app.name,"docstatus":1})
        commission.supersede_and_recreate(disb, TAG+" revised lender schedule review")
    return app.name


def insert(dt, **values):
    return frappe.get_doc({"doctype":"DSA "+dt, **values}).insert()


def mode(company):
    rows = frappe.get_all("Mode of Payment Account",filters={"company":company},fields=["parent","default_account"],order_by="parent")
    for row in rows:
        if row.default_account and frappe.db.get_value("Account",row.default_account,"account_type")=="Bank" and frappe.db.get_value("Mode of Payment",row.parent,"enabled"):
            return row.parent
    raise ValueError("No bank mode")


def invoice(c):
    if c.commission_invoice or c.sales_invoice or c.status!="Accrued":
        return
    batch = insert("Commission Invoice",lender=c.lender,company=c.company,receiver_entity=c.commission_receiver_entity,
                   period_from=c.calculation_date,period_to=nowdate(),invoice_date=nowdate(),
                   remarks=TAG+" lender claim",items=[{"commission":c.name}])
    batch.submit_for_approval()
    batch.reload()
    batch.approve()
    batch.reload()
    batch.generate_invoice()
    batch.reload()
    si = frappe.get_doc("Sales Invoice",batch.sales_invoice)
    if not si.docstatus:
        si.submit()


def receive(c):
    if c.status!="Invoiced" or not c.sales_invoice:
        return
    if frappe.db.exists("DSA Payout Statement Item",{"commission":c.name}):
        raise ValueError("Existing statement needs review")
    ref = TAG+"R"+core.digits(c.name,12)
    # ERPNext can round the payable to whole rupees. Preserve any DSA variance.
    balance = frappe.db.get_value("Sales Invoice",c.sales_invoice,"outstanding_amount")
    amount = min(balance,c.outstanding_amount)
    if amount <= 0:
        raise ValueError("No open sales invoice balance")
    url = core.private_file(ref+".pdf", TAG+" synthetic lender advice", [c.name, str(amount)])
    st = insert("Lender Payout Statement",lender=c.lender,company=c.company,receiver_entity=c.commission_receiver_entity,
                statement_date=nowdate(),period_from=c.calculation_date,period_to=nowdate(),statement_file=url,
                mode_of_payment=mode(c.company),receipt_reference=ref,receipt_date=nowdate(),
                items=[{"commission":c.name,"reported_amount":amount,"tds_amount":0}])
    st.submit()
    core.fix_attachment(st.doctype,st.name,"statement_file")

def payout(c, share, pending=False):
    if c.status!="Received" or share.status!="Accrued" or share.share_type=="DSA Override":
        return
    ref = TAG+"P"+core.digits(share.name,12)
    mop = mode(c.company)
    if share.share_type=="Franchise Share":
        if share.settlement_reference:
            return
        doc = insert("Franchise Settlement",franchise_entity=share.beneficiary,company=c.company,
                     period_from=c.calculation_date,period_to=nowdate(),remarks=TAG+" franchise payout",
                     items=[dict(commission=c.name,share_row=share.name,gross_share=share.outstanding_amount)])
        doc.submit_for_approval()
        doc.reload()
        doc.approve()
        doc.reload()
        doc.generate_invoice()
        doc.reload()
        doc.record_payment(doc.outstanding_amount,mop,ref,nowdate(),nowdate())
    else:
        if frappe.db.exists("DSA Commission Settlement Item", {"share_row":share.name}):
            return
        st = insert("Commission Settlement",settlement_type="Payout To Beneficiary",posting_date=nowdate(),
                    company=c.company,party_doctype=share.beneficiary_doctype,party=share.beneficiary,
                    mode_of_payment=mop,reference_no=ref,reference_date=nowdate(),
                    items=[dict(commission=c.name,share_row=share.name,amount=share.outstanding_amount)])
        if not pending:
            st.submit()


def review(c, i):
    """Keep draft recoveries and pending payouts distinct from posted amounts."""
    if i == 32 and c.status == "Accrued" and not frappe.db.exists("DSA Commission Adjustment", {"commission":c.name}):
        adj = insert("Commission Adjustment",commission=c.name,amount=round(c.gross_commission * .02,2),
                     reason=TAG+" lender quarterly volume incentive")
        adj.submit()
    if i == 29 and c.status == "Received" and not frappe.db.exists("DSA Commission Clawback", {"commission":c.name}):
        ref = TAG+"CB"+core.digits(c.name,10)
        reason = TAG+" early prepayment recovery pending lender review"
        evidence = core.private_file(ref+".pdf", TAG+" synthetic advice", [c.name,reason])
        doc = insert("Commission Clawback",commission=c.name,lender_reference=ref,reason=reason,
                     evidence=evidence,clawback_date=nowdate(),lender_clawback_amount=round(c.received_amount*.1,2))
        core.fix_attachment(doc.doctype,doc.name,"evidence")
        doc.submit_for_approval()


def run(confirmed=False, limit=68):
    if not 1 <= int(limit) <= 68:
        raise ValueError("Invalid scenario count")
    if confirmed is not True or frappe.local.site!="dsa-management.localhost" or not frappe.conf.allow_tests:
        raise ValueError("Only for confirmed isolated development site")
    if frappe.db.exists("Webhook",{"enabled":1}) or frappe.db.exists("Email Account",{"enable_outgoing":1}):
        raise ValueError("Outbound automation enabled")
    if frappe.db.get_single_value("DSA Settings","credit_bureau_mode")!="Manual" or frappe.db.exists("DSA Lender",{"integration_mode":"API"}):
        raise ValueError("Manual providers required")
    if not frappe.db.sql("select get_lock('dsa26_demo',0)")[0][0]:
        raise ValueError("Seed already running")
    muted = frappe.flags.mute_emails
    try:
        frappe.flags.mute_emails=True
        return _run(limit)
    finally:
        frappe.flags.mute_emails=muted
        frappe.db.sql("select release_lock('dsa26_demo')")


def _run(limit):
    errors = Counter()
    def step(fn,*args):
        try:
            result = fn(*args)
            frappe.db.commit()
            return result
        except Exception as exc:
            frappe.db.rollback()
            frame = traceback.extract_tb(exc.__traceback__)[-1]
            key = (fn.__name__,frame.name,frame.lineno,type(exc).__name__)
            errors[key]+=1
            if errors[key]==1:
                print(i,key,[(f.name,f.lineno) for f in traceback.extract_tb(exc.__traceback__)[-6:]],flush=True)
            return None

    for i in range(1,int(limit)+1):
        app = step(application,i)
        if not app or i>32:
            continue
        for n in frappe.get_all(COM,filters={"application":app,"status":("not in",["Superseded","Cancelled"])},pluck="name"):
            if i == 32:
                step(review,frappe.get_doc(COM,n),i)
                continue
            step(invoice,frappe.get_doc(COM,n))
            step(receive,frappe.get_doc(COM,n))
            c = frappe.get_doc(COM,n)
            if i == 29:
                step(review,c,i)
            for share in c.shares:
                step(payout,c,share,i==31)
        if i<=15 and frappe.db.get_value(APP,app,"status")=="Disbursed":
            step(api.close_application,app,TAG+" fully reconciled")
    return {"failures":sum(errors.values())}
