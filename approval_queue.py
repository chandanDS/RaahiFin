"""Owner-scoped, read-only approval queue summaries.

Callers must supply records belonging to the signed-in organization. Counts,
amounts, and review rows use the same selection; funding is counted only when
its payment record is settled.
"""

QUEUE_STAGES = ("Open", "Approved", "Rejected", "All")
OPEN_STATUSES = ("Pending", "Held")


def queue_counts(records):
    """Status totals for the complete, already-owner-scoped approval type."""
    statuses = records["status"]
    return {
        "All": len(records),
        "Open": int(statuses.isin(OPEN_STATUSES).sum()),
        "Approved": int(statuses.eq("Approved").sum()),
        "Rejected": int(statuses.eq("Rejected").sum()),
    }


def queue_view(records, stage):
    """Select precisely the same records for cards, table, and review list."""
    if stage not in QUEUE_STAGES:
        raise ValueError("Unknown approval queue")
    if stage == "All":
        return records.copy()
    if stage == "Open":
        return records.loc[records["status"].isin(OPEN_STATUSES)].copy()
    return records.loc[records["status"].eq(stage)].copy()


def emergency_summary(view, payments):
    """Reported requested amount is separate from the actual settled amount."""
    settled = payments.loc[
        payments["request_id"].isin(view["id"])
        & payments["status"].eq("Simulated settled")
    ]
    return {
        "count": len(view),
        "requested": float(view["amount"].sum()),
        "high_risk": int(view["risk"].ge(60).sum()),
        "settled": float(settled["amount"].sum()),
    }


def reimbursement_summary(view):
    """Approved reimbursement decisions record a simulated bank transfer."""
    approved = view.loc[view["status"].eq("Approved")]
    return {
        "count": len(view),
        "claimed": float(view["amount"].sum()),
        "reimbursed": float(approved["amount"].sum()),
    }
