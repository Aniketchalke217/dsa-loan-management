
"""Realistic demo / starter data for the DSA Loan Management System.

    bench --site dsa-management.localhost execute dsa_loan_management.seed.run

Options:
    run(accounting=0)                  skips ERPNext-dependent accounting steps.
    run(only="S15,S16")                builds only selected applications.
    run(password="...")                sets the demo password for seeded users.
    run(skip_tasks=1)                  skips daily automation.
    run(include_adjustments=0)         skips commission adjustments.

Accounting, commission adjustments and daily automation are disabled by default.
"""

from __future__ import annotations

import frappe

from . import core


def _phase(label, fn, *a, **kw):
    out = [None]
    failures_before = len(core.REPORT.failures)

    with core.guarded(label):
        out[0] = fn(*a, **kw)

    frappe.db.commit()
    failures = len(core.REPORT.failures) - failures_before
    if failures:
        print(f"  incomplete: {label} ({failures} failed operation(s))")
    else:
        print(f"  done: {label}")

    return out[0]


def run(
    accounting=0,
    only=None,
    password=None,
    skip_tasks=1,
    include_adjustments=0,
):
    from dsa_loan_management.setup.install import run_setup

    from . import crm, ledger, masters, org, pipeline

    report = core.reset_report()

    frappe.set_user("Administrator")
    frappe.flags.mute_emails = True

    password = password or core.PASSWORD
    company = core.default_company()

    if not company:
        frappe.throw(
            "No Company exists. Finish the ERPNext setup wizard before seeding."
        )

    print(f"Seeding DSA data for company {company} ...")

    # Setup
    _phase(
        "setup (roles, custom fields, defaults)",
        run_setup,
    )

    # Settings and master data
    _phase("settings", masters.seed_settings, company)
    _phase("loan & document types", masters.seed_types)
    _phase("loan products", masters.seed_products)
    _phase("lenders", masters.seed_lenders)
    _phase("lender loan products", masters.seed_lender_products)
    _phase("commission rules", masters.seed_rules)

    # Organisation
    _phase("entities", org.seed_entities, company)
    _phase("staff, users, roles", org.seed_staff, company, password)
    _phase("units", org.seed_units)
    _phase("unit memberships", org.seed_memberships)
    _phase("teams", org.seed_teams)
    _phase("agents", org.seed_agents, password)

    # CRM
    _phase("CRM leads", crm.seed_extra_leads)

    # Loan application pipeline
    print("  building loan applications (this is the slow part) ...")

    pipeline.seed_pipeline(
        set(only.split(",")) if only else None
    )

    # Commission adjustments
    if int(include_adjustments):
        _phase(
            "commission adjustments",
            ledger.seed_adjustments,
        )
    else:
        print("  skipped: commission adjustments")

    # Optional ERPNext accounting
    if int(accounting):
        mop = _phase(
            "accounting setup",
            ledger.setup_accounting,
            company,
        )

        if mop:
            _phase(
                "accounting flow",
                ledger.seed_accounting,
                company,
                mop,
            )
    else:
        print("  skipped: accounting")

    # Optional daily automation
    if not int(skip_tasks):
        from dsa_loan_management import tasks

        _phase(
            "daily automation (reminders, retries)",
            tasks.daily,
        )
    else:
        print("  skipped: daily automation")

    frappe.db.commit()

    _print(report)

    return {
        "created": report.created,
        "failures": len(report.failures),
    }


def _print(r):
    print("\n==== DSA seed summary ====")

    dts = sorted(
        d
        for d in frappe.get_all(
            "DocType",
            filters={
                "module": "DSA",
                "istable": 0,
                "issingle": 0,
            },
            pluck="name",
        )
    )

    print(f"{'DocType':<38}{'records':>8}")

    for dt in dts + [
        "CRM Lead",
        "CRM Deal",
        "Employee",
        "Supplier",
    ]:
        if frappe.db.exists("DocType", dt):
            print(
                f"{dt:<38}{frappe.db.count(dt):>8}"
            )

    print(
        f"\ncreated this run: "
        f"{sum(r.created.values())}, "
        f"already present: {sum(r.skipped.values())}"
    )

    for n in r.notes:
        print("NOTE:", n)

    if r.failures:
        print(
            f"\n{len(r.failures)} step(s) failed and were rolled back "
            "(details also in Error Log, title 'DSA seed: ...'):"
        )

        for label, err in r.failures:
            print(f" - {label}: {err}")

    print(
        "\nUsers share the demo password given to run() "
        "(default in seed/core.py). Change it before any non-local use."
    )
