"""Pure business calculations. No Frappe imports so they are unit-testable anywhere."""
from __future__ import annotations

from datetime import date
from decimal import ROUND_HALF_UP, Decimal


def _d(v) -> Decimal:
	return Decimal(str(v or 0))


def money(v) -> float:
	return float(_d(v).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def calc_emi(principal, annual_rate_pct, months) -> float:
	p, n = _d(principal), int(months or 0)
	if p <= 0 or n <= 0:
		return 0.0
	r = _d(annual_rate_pct) / Decimal(1200)
	if r == 0:
		return money(p / n)
	f = (1 + r) ** n
	return money(p * r * f / (f - 1))


def calc_ratio_pct(numerator, denominator) -> float:
	if not _d(denominator):
		return 0.0
	return money(_d(numerator) * 100 / _d(denominator))


def age_on(dob: date, on: date) -> int:
	return on.year - dob.year - ((on.month, on.day) < (dob.month, dob.day))


DEFAULT_THRESHOLDS = {
	"max_foir": 50.0, "max_ltv": 80.0, "min_credit_score": 650,
	"low_max": 25, "medium_max": 50, "high_max": 75,
}


def score_risk(credit_score, foir, ltv, cheque_bounces=0, overdue_accounts=0, income_verified=False,
			   employment_verified=False, thresholds=None):
	"""Return (risk_score 0..100 where higher is riskier, category, eligibility_result, reasons)."""
	t = {**DEFAULT_THRESHOLDS, **(thresholds or {})}
	score, reasons = 0, []
	cs = int(credit_score or 0)
	if cs <= 0:
		score += 35; reasons.append("No credit score available")
	elif cs >= 750:
		pass
	elif cs >= t["min_credit_score"]:
		score += 15
	else:
		score += 35; reasons.append("Credit score below minimum")
	f = float(foir or 0)
	if f > t["max_foir"]:
		score += 25; reasons.append("FOIR above limit")
	elif f > t["max_foir"] * 0.8:
		score += 10
	l = float(ltv or 0)
	if l > t["max_ltv"]:
		score += 20; reasons.append("LTV above limit")
	elif l > t["max_ltv"] * 0.9:
		score += 8
	if int(cheque_bounces or 0) > 0:
		score += min(10, 3 * int(cheque_bounces))
		reasons.append("Cheque / ECS bounces in last 6 months")
	if int(overdue_accounts or 0) > 0:
		score += 10; reasons.append("Overdue accounts on bureau report")
	if not income_verified:
		score += 5; reasons.append("Income not verified")
	if not employment_verified:
		score += 5; reasons.append("Employment not verified")
	score = min(100, score)
	cat = ("Low" if score <= t["low_max"] else "Medium" if score <= t["medium_max"]
		   else "High" if score <= t["high_max"] else "Very High")
	hard_fail = (cs > 0 and cs < t["min_credit_score"]) or f > t["max_foir"] or l > t["max_ltv"]
	elig = "Not Eligible" if hard_fail or cat == "Very High" else ("Conditionally Eligible" if cat == "High" else "Eligible")
	return score, cat, elig, reasons


def check_eligibility(ctx: dict, product: dict):
	"""ctx: amount, tenure_months, state, city, pincode, employment_type, monthly_income, age,
	credit_score, foir, ltv, employment_years.  product: lender-product limits + eligibility rows + geography.
	Returns (eligible, [reasons])."""
	reasons = []
	amt, ten = float(ctx.get("amount") or 0), int(ctx.get("tenure_months") or 0)
	if product.get("min_loan_amount") and amt < product["min_loan_amount"]:
		reasons.append("Amount below lender minimum")
	if product.get("max_loan_amount") and amt > product["max_loan_amount"]:
		reasons.append("Amount above lender maximum")
	if product.get("min_tenure_months") and ten < product["min_tenure_months"]:
		reasons.append("Tenure below lender minimum")
	if product.get("max_tenure_months") and ten > product["max_tenure_months"]:
		reasons.append("Tenure above lender maximum")
	geo = product.get("geography") or []
	if geo:
		def m(row):
			ok = True
			for key, c in (("state", "state"), ("city", "city")):
				if row.get(key) and (ctx.get(c) or "").strip().lower() != row[key].strip().lower():
					ok = False
			if row.get("pincode_prefix") and not (ctx.get("pincode") or "").startswith(row["pincode_prefix"]):
				ok = False
			return ok
		hits = [r for r in geo if m(r)]
		if any(not r.get("is_serviceable", 1) for r in hits):
			reasons.append("Location explicitly excluded by lender")
		elif not any(r.get("is_serviceable", 1) for r in hits):
			reasons.append("Location not serviceable by lender")
	rows = product.get("eligibility") or []
	if rows:
		et = ctx.get("employment_type")
		cands = [r for r in rows if r.get("employment_type") in (None, "", "Any", et)]
		if not cands:
			reasons.append("Employment type not accepted by lender")
		else:
			row_reasons = []
			ok_any = False
			for r in cands:
				rr = []
				if r.get("min_monthly_income") and float(ctx.get("monthly_income") or 0) < r["min_monthly_income"]:
					rr.append("Income below lender minimum")
				age = ctx.get("age")
				if age is not None and r.get("min_age") and age < r["min_age"]:
					rr.append("Applicant younger than lender minimum age")
				if age is not None and r.get("max_age") and age > r["max_age"]:
					rr.append("Applicant older than lender maximum age")
				if r.get("min_credit_score") and int(ctx.get("credit_score") or 0) < r["min_credit_score"]:
					rr.append("Credit score below lender minimum")
				if r.get("max_foir") and ctx.get("foir") is not None and float(ctx["foir"]) > r["max_foir"]:
					rr.append("FOIR above lender limit")
				if r.get("max_ltv") and ctx.get("ltv") is not None and float(ctx["ltv"]) > r["max_ltv"]:
					rr.append("LTV above lender limit")
				if r.get("min_employment_years") and float(ctx.get("employment_years") or 0) < r["min_employment_years"]:
					rr.append("Employment tenure below lender minimum")
				if not rr:
					ok_any = True
				row_reasons = rr if not row_reasons else row_reasons
			if not ok_any:
				reasons.extend(row_reasons)
	return (not reasons), reasons


def calc_commission(base, calculation_type, value, min_amount=0, max_amount=0) -> float:
	if calculation_type == "Percentage":
		amt = _d(base) * _d(value) / Decimal(100)
	elif calculation_type == "Fixed":
		amt = _d(value)
	else:
		raise ValueError("Unknown calculation type: %s" % calculation_type)
	if min_amount and amt < _d(min_amount):
		amt = _d(min_amount)
	if max_amount and amt > _d(max_amount):
		amt = _d(max_amount)
	return money(amt)


def select_rule(rules, ctx, on: date):
	"""Pick the most specific active rule. rules: list of dicts. ctx keys: lender, loan_product,
	lender_loan_product, business_model, commission_arrangement. Non-matching specific fields exclude a rule."""
	best, best_key, ambiguous = None, None, False
	for r in rules:
		if not r.get("is_active", 1):
			continue
		if r.get("valid_from") and on < _to_date(r["valid_from"]):
			continue
		if r.get("valid_to") and on > _to_date(r["valid_to"]):
			continue
		spec, ok = 0, True
		for key, weight in (("lender_loan_product", 8), ("lender", 4), ("loan_product", 2),
							("business_model", 1), ("commission_arrangement", 1)):
			if r.get(key):
				if r[key] != ctx.get(key):
					ok = False; break
				spec += weight
		if not ok:
			continue
		k = (-spec, int(r.get("priority") or 10))
		if best_key is None or k < best_key:
			best, best_key, ambiguous = r, k, False
		elif k == best_key:
			ambiguous = True
	if ambiguous:
		raise ValueError("Multiple matching commission rules have equal specificity and priority.")
	return best


def _to_date(v):
	if isinstance(v, date):
		return v
	y, m, d = str(v)[:10].split("-")
	return date(int(y), int(m), int(d))


def apply_tax(amount, rate_pct) -> float:
	return money(_d(amount) * _d(rate_pct) / Decimal(100))


def releasable_amount(share_amount, share_paid, received_ratio) -> float:
	"""Amount of a share that can be paid out now, given the fraction of the commission invoice received."""
	ratio = min(max(_d(received_ratio), Decimal(0)), Decimal(1))
	return money(max(Decimal(0), _d(share_amount) * ratio - _d(share_paid)))


def derive_status(total, settled) -> str:
	t, s = _d(total), _d(settled)
	if s <= 0:
		return "unsettled"
	return "settled" if s >= t else "partial"


def pick_slab(slabs, amount):
	"""Return the first slab whose [min, max] range contains the amount (max blank/0 = open ended), else None."""
	a = _d(amount)
	for s in sorted(slabs or [], key=lambda x: _d(x.get("min_amount"))):
		lo, hi = _d(s.get("min_amount")), s.get("max_amount")
		if a >= lo and (not hi or a <= _d(hi)):
			return s
	return None


def allocate_proportionally(total, weights):
	"""Split total across weights; the last row absorbs the rounding so the parts always add up exactly."""
	w = [_d(x) for x in weights]
	s = sum(w)
	if not w:
		return []
	if s <= 0:
		return [0.0] * len(w)
	out, used = [], Decimal(0)
	for i, x in enumerate(w):
		part = (_d(total) - used) if i == len(w) - 1 else (_d(total) * x / s).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
		out.append(float(part)); used += part
	return out


def variance(expected, reported):
	d = _d(reported) - _d(expected)
	return money(d), ("Match" if abs(d) < Decimal("0.005") else "Short Payment" if d < 0 else "Excess Payment")
