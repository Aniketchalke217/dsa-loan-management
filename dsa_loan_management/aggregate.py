"""Parent-application summary status derived from independent lender submissions.

AGGREGATION POLICY (single source of truth; see docs/WORKFLOWS.md):
  Considered: lender submissions that are not Draft.  Rejected / Withdrawn ones are "dead".
  The application shows the FURTHEST stage reached by any live submission:
     Disbursed             - at least one live sanction exists AND every accepted sanction is fully disbursed
     Partially Disbursed   - any money disbursed, or some accepted sanction not fully disbursed
     Ready for Disbursement- some submission has a verified agreement (Agreement Executed)
     Agreement Processing  - some submission is at Agreement Pending
     Sanctioned            - some submission is Sanctioned
     Lender Submission     - some submission is Submitted / Query Raised / Under Review
     Rejected              - there is >=1 non-draft submission and all of them are Rejected/Withdrawn with >=1 Rejected
  Nothing is ever copied between submissions; each keeps its own status. The parent is a read-model only.
"""
from __future__ import annotations

LIVE_ACTIVE = {"Submitted", "Query Raised", "Under Review"}
DEAD = {"Rejected", "Withdrawn"}
AGGREGATED_APP_STATES = {"Lender Submission", "Sanctioned", "Agreement Processing", "Ready for Disbursement",
						 "Partially Disbursed", "Disbursed", "Rejected", "Internally Approved"}


def derive_status(links: list[dict]):
	"""links: dicts with status, disbursement_status. Returns the derived application status or None (no change)."""
	live = [l for l in links if l["status"] != "Draft"]
	if not live:
		return None
	alive = [l for l in live if l["status"] not in DEAD]
	if not alive:
		return "Rejected" if any(l["status"] == "Rejected" for l in live) else "Internally Approved"
	accepted = [l for l in alive if l["status"] in ("Agreement Executed", "Partially Disbursed", "Disbursed")]
	if any(l.get("disbursement_status") in ("Partially Disbursed", "Fully Disbursed") for l in alive):
		if accepted and all(l.get("disbursement_status") == "Fully Disbursed" for l in accepted):
			return "Disbursed"
		return "Partially Disbursed"
	if accepted:
		return "Ready for Disbursement"
	if any(l["status"] == "Agreement Pending" for l in alive):
		return "Agreement Processing"
	if any(l["status"] == "Sanctioned" for l in alive):
		return "Sanctioned"
	return "Lender Submission"


def summary_text(links: list[dict]) -> str:
	return "; ".join(f"{l['lender']}: {l['status']}" for l in links if l["status"] != "Draft")
