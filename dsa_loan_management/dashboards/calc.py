"""Pure dashboard calculations and the single source of truth for business definitions. No Frappe imports (unit-tested).

DEFINITIONS (used by every dashboard, card and chart)
  Terminal application      Closed, Cancelled, Rejected, Internally Rejected
  Active application        any non-terminal status (Disbursed still counts: it stays open until commission is settled and it is Closed)
  In-progress application   Active and not yet Disbursed
  Sanctioned application    reached Sanctioned or later (Closed included)
  Sanctioned amount         sum of ACCEPTED sanctions (agreement verified). Offers from several lenders for the same loan are
                            never added together; open offers are shown separately as "sanction offers".
  Disbursed amount          sum of confirmed (submitted, not cancelled) disbursements
  Commission earned         sum of gross commission of non-cancelled calculations (ex-GST, adjustments included)
  Commission invoiced       invoice total (incl. GST) of commissions that have an invoice
  Commission received       cash received against invoices (TDS withheld by the lender is reported separately)
  Commission outstanding    outstanding receivable of INVOICED commissions (invoiced - received - TDS)
  Unbilled commission       invoice total of accrued commissions that are not yet invoiced
"""
from __future__ import annotations

from datetime import date, timedelta

TERMINAL_APP = ("Closed", "Cancelled", "Rejected", "Internally Rejected")
APP_STATUS_ORDER = ["Draft", "Document Collection", "Document Verification", "Credit Verification", "Risk Assessment", "Internally Approved",
					"Internally Rejected", "Lender Submission", "Sanctioned", "Agreement Processing", "Ready for Disbursement", "Partially Disbursed",
					"Disbursed", "Closed", "Rejected", "On Hold", "Cancelled"]
IN_PROGRESS_EXCLUDE = TERMINAL_APP + ("Disbursed",)
DOC_PHASE = ("Draft", "Document Collection", "Document Verification")
CREDIT_PHASE = ("Credit Verification", "Risk Assessment")
SANCTIONED_PLUS = ("Sanctioned", "Agreement Processing", "Ready for Disbursement", "Partially Disbursed", "Disbursed", "Closed")
DISBURSED_PLUS = ("Partially Disbursed", "Disbursed", "Closed")
PENDING_DISBURSEMENT = ("Ready for Disbursement", "Partially Disbursed")
COMPLETED_APP = ("Disbursed", "Closed")
INVOICED_COMMISSION = ("Invoiced", "Partially Received", "Received")
OPEN_RECEIVABLE = ("Invoiced", "Partially Received")
LEAD_STATUSES = ("New", "Contacted", "Qualified", "Unqualified")

PRESETS = ("Last 30 Days", "This Month", "Last Month", "This Quarter", "This Financial Year", "Last 12 Months", "All Time")


def fy_start(today: date) -> date:
	"""Indian financial year starts on 1 April."""
	return date(today.year if today.month >= 4 else today.year - 1, 4, 1)


def month_start(d: date) -> date:
	return d.replace(day=1)


def add_months(d: date, n: int) -> date:
	m = d.month - 1 + n
	return date(d.year + m // 12, m % 12 + 1, 1)


def period_bounds(preset: str | None, today: date, date_from: date | None = None, date_to: date | None = None):
	"""Return (from, to) inclusive, or (None, None) for all time. Explicit dates override the preset."""
	if date_from or date_to:
		if date_from and date_to and date_to < date_from:
			raise ValueError("Date To precedes Date From")
		return date_from, date_to
	p = preset or "This Financial Year"
	if p == "All Time":
		return None, None
	if p == "Last 30 Days":
		return today - timedelta(days=29), today
	if p == "This Month":
		return month_start(today), today
	if p == "Last Month":
		first = add_months(month_start(today), -1)
		return first, month_start(today) - timedelta(days=1)
	if p == "This Quarter":
		qm = (today.month - 1) // 3 * 3 + 1
		return date(today.year, qm, 1), today
	if p == "This Financial Year":
		return fy_start(today), today
	if p == "Last 12 Months":
		return add_months(month_start(today), -11), today
	raise ValueError(f"Unknown period {p}")


def pct(numerator, denominator, digits=1) -> float:
	return round(100.0 * float(numerator or 0) / float(denominator), digits) if denominator else 0.0


def avg_days(pairs) -> float | None:
	"""pairs: (start, end) datetimes/dates; ignores rows missing either end or negative spans."""
	spans = []
	for s, e in pairs:
		if s and e:
			d = (e - s).total_seconds() / 86400.0 if hasattr(e, "hour") and hasattr(s, "hour") else float((e - s).days)
			if d >= 0:
				spans.append(d)
	return round(sum(spans) / len(spans), 1) if spans else None


def month_labels(start: date, end: date) -> list[str]:
	out, cur = [], month_start(start)
	while cur <= end:
		out.append(cur.strftime("%b %Y"))
		cur = add_months(cur, 1)
	return out


def bucket_monthly(dates, start: date, end: date, values=None):
	"""Count (or sum `values`) per calendar month between start and end; returns (labels, series)."""
	labels = month_labels(start, end)
	idx = {l: i for i, l in enumerate(labels)}
	series = [0.0] * len(labels)
	for n, d in enumerate(dates):
		if d is None:
			continue
		d = d.date() if hasattr(d, "hour") else d
		i = idx.get(d.strftime("%b %Y"))
		if i is not None:
			series[i] += float(values[n]) if values is not None else 1
	return labels, series


def top_n(rows: list[dict], key: str, n: int = 10, other_label: str = "Others"):
	"""Keep the n largest rows by `key`, collapsing the rest so charts stay readable."""
	rows = sorted(rows, key=lambda r: r.get(key) or 0, reverse=True)
	if len(rows) <= n:
		return rows
	rest = rows[n:]
	return rows[:n] + [{**{k: 0 for k in rows[0] if isinstance(rows[0][k], (int, float))}, "label": other_label,
						**{k: sum(r.get(k) or 0 for r in rest) for k in rows[0] if isinstance(rows[0][k], (int, float))}}]
