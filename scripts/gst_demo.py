"""Run from the app root with ../../env/bin/python scripts/gst_demo.py. Never connects to a site."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch, MagicMock

import frappe
from frappe import _dict as Row
from dsa_loan_management import accounting as sales, purchase_gst as purchases

DAY = "2026-12-18"
COMPANY = "Demo Services"
CFG = Row(sales_intrastate_gst="Local", sales_interstate_gst="Inter",
          purchase_intrastate_gst="Local", purchase_interstate_gst="Inter")


def example(kind, destination, base, paid, reverse=False):
    selling = kind == "Sales"
    local = destination == "27"
    keys = [] if reverse else (["CGST", "SGST"] if local else ["IGST"])
    taxes = [Row(account_head=f"{'Output' if selling else 'Input'} {key}", rate=18 / len(keys),
                 charge_type="On Net Total", category="Total", add_deduct_tax="Add") for key in keys]
    partner = "Demo Lender" if selling else "Demo " + kind
    invoice = Row(company=COMPANY, posting_date=DAY, customer=partner, supplier=partner,
                  taxes=taxes, remarks=sales.RCM_NOTE if reverse else "")
    invoice.set = invoice.__setitem__
    invoice.append_taxes_from_master = lambda: invoice.update(taxes=taxes)
    refs = dict(company_registration="DEMO-C", party_registration="DEMO-P")
    records = {
        "DEMO-C": Row(party_type="Company", party=COMPANY, state_code="27"),
        "DEMO-P": Row(party_type="Customer" if selling else "Supplier", party=partner,
                      state_code=destination if selling else "27")
    }
    for key, record in records.items():
        record.update(dict(reviewed_by="Demo", status="Registered", valid_from="2026-01-01",
                           gstin="TEST-ONLY-" + key))
    def lookup(dt, name):
        if dt == "DSA GST Registration":
            return records[name]
        assert name == ("Local" if local else "Inter")
        return Row(company=COMPANY, taxes=taxes)
    profile = Row(company=COMPANY, lender=partner, supplier_state="27", place_of_supply=destination,
                  effective_from="2026-04-01", treatment="Reverse Charge" if reverse else "Forward Charge", **refs)
    with patch.object(frappe, "get_doc", side_effect=lookup), patch.object(frappe, "db", MagicMock()) as db, \
            patch.object(sales, "get_currency_precision", return_value=2), \
            patch.object(frappe, "get_system_settings", return_value=None), patch.object(sales, "company_config", return_value=CFG):
        db.exists.return_value = True
        db.get_value.return_value = Row(company=COMPANY, account_type="Tax", root_type="Liability")
        if selling:
            rate, gst, fields = sales.commission_gst(dict(gst_profiles=[profile]), COMPANY, partner, DAY, base)
            row = Row(fields, gst_rate=rate)
            batch = SimpleNamespace(company=COMPANY, lender=partner, items=[Row(commission="DEMO")])
            with patch.object(frappe, "get_all", return_value=[row]):
                template, expected, rcm = sales.batch_gst(batch, CFG)
            db.get_value.side_effect = lambda dt, *args, **kwargs: row if dt == "DSA Commission" else partner
            sales.check_sales_registration(invoice, batch, assign=True)
            sales.check_sales_registration(invoice, batch)
            invoice.taxes_and_charges = template
            for tax in taxes:
                tax.tax_amount = base * tax.rate / 100
            sales.validate_gst_invoice(invoice, template, expected, rcm)
        else:
            doc = Row(doctype="DSA Commission Settlement" if kind=="Agent" else "DSA Franchise Settlement",
                      company=COMPANY, supplier_bill_no="EXAMPLE", supplier_bill_date=DAY, posting_date=DAY,
                      supplier_state_code="27", supply_state_code=destination, total_amount=base,
                      net_before_tds=base, supplier_gst=base * 0.18, **refs)
            _, fields, _ = purchases.breakdown(doc, CFG)
            for key in keys:
                doc["input_" + key.lower()] = fields[key.lower() + "_amount"]
            invoice.taxes = []
            expected = purchases.prepare_invoice(invoice, doc, CFG)
            for tax in taxes:
                tax.tax_amount_after_discount_amount = base * tax.rate / 100
            purchases.verify_invoice(invoice, expected)
            gst = sum(fields.values())
        assert gst == (0 if reverse else base * 0.18)
        assert invoice.tax_id == records["DEMO-P"].gstin
        split = [fields.get(k + "_amount", 0) for k in ("cgst", "sgst", "igst")]
        assert sum(split) == gst
        return [partner, "Reverse charge" if reverse else ("Intrastate" if local else "Interstate"),
                base, *split, base + gst, paid, base + gst - paid]


def render():
    examples = [example("Sales", "27", 100000, 100000), example("Sales", "24", 50000, 30000),
                example("Sales", "27", 20000, 20000, True), example("Agent", "27", 10000, 10000),
                example("Franchise", "24", 25000, 0)]
    assert [r[-1] for r in examples] == [18000, 29000, 0, 1800, 29500]
    html = """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>DSA GST demonstration</title><style>
body{background:#f2f6f6;color:#143336;font:16px/1.5 system-ui;margin:5vw}
main{max-width:1180px;margin:auto}small{font-weight:700;letter-spacing:.12em;color:#006954}
h1{font-size:clamp(26px,4vw,44px);line-height:1.15;margin:.4em 0}
h2{font-size:20px;margin-top:36px}section{overflow:auto;border-radius:12px}
table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums;background:white}
th,td{padding:14px 12px;text-align:right;white-space:nowrap;border-bottom:1px solid #dce6e5}
th{background:#153d43;color:white;font-size:14px}td:last-child{background:#dbf4ea;font-weight:700}
:is(th,td):nth-child(-n+2){text-align:left}aside{border-left:4px solid #007861;padding:12px 18px;background:white;margin-top:28px}
@media print{body{margin:0;font-size:11px}th,td{padding:6px;color:black}section{overflow:visible}@page{size:landscape}}
</style><main><small>OFFLINE DEMO · FICTIONAL DATA · INR</small>
<h1>How GST changes the unpaid balance</h1>
<p>These examples add GST to the original amount and keep payments unchanged. They assume 18% forward charge except for the reverse-charge example. TDS and other adjustments are excluded.</p>"""
    for title, rows in [("Sales · amounts to collect", examples[:3]), ("Purchases · amounts to pay", examples[3:])]:
        html += f"<h2>{title}</h2><section><table><thead><tr>"
        html += "".join(f"<th>{label}</th>" for label in ["Party", "Treatment", "Base", "CGST", "SGST", "IGST", "Total", "Paid", "Balance"])
        html += "</tr></thead><tbody>"
        for row in rows:
            html += "<tr>" + "".join(f"<td>{x}</td>" if isinstance(x,str) else f"<td>{x:,.2f}</td>" for x in row) + "</tr>"
        html += "</tbody></table></section>"
    html += """<aside>In the first sale, the lender already paid ₹1,00,000. Adding ₹9,000 CGST and ₹9,000 SGST leaves ₹18,000 to collect. In the reverse-charge example the supplier adds no GST to the bill.</aside>
<p>All registrations and ledger lookups are simulated. No accounting entries were posted. This illustration cannot be used as an invoice or tax filing.</p></main></html>"""
    Path(__file__).resolve().parents[1].joinpath("docs/GST_DEMO.html").write_text(html, encoding="utf8")
    print("Five offline scenarios passed")


if __name__ == "__main__":
    render()
