"""Read-only financial reporting over owner-scoped RaahiFin records."""
from datetime import date
import pandas as pd

OPEN = ("Pending", "Held")
SETTLED = "Simulated settled"

def trip_scope(trips, vehicle=None, driver=None, route=None, status=None, trip=None):
    """Filter by stable IDs and exact route/status; never add rows."""
    out = trips.copy()
    for column, value in (("vehicle_id",vehicle),("driver_id",driver),("status",status),("id",trip)):
        if value is not None:
            out=out[out[column].eq(value)]
    if route is not None:
        out=out[(out.origin+" → "+out.destination).eq(route)]
    return out

def date_scope(frame, column, start=None, end=None):
    """Inclusive event dates; undated historical records remain visible in All time."""
    if start is None and end is None:return frame.copy()
    dates=pd.to_datetime(frame[column],errors="coerce",format="mixed").dt.normalize()
    mask=dates.notna()
    if start is not None:mask &= dates.ge(pd.Timestamp(start))
    if end is not None:mask &= dates.le(pd.Timestamp(end))
    return frame[mask].copy()

def transaction_search(frame, query, columns):
    if not query.strip():return frame.copy()
    mask=pd.Series(False,index=frame.index)
    for col in columns:
        if col in frame:mask |= frame[col].fillna("").astype(str).str.contains(query.strip(),case=False,regex=False)
    return frame[mask].copy()

def payment_events(payments,requests,reimbursements,expenses):
    """Payment ledger = settled emergency payment records plus approved reimbursement events.
    Initial budget entries are allocations, not payment events. No inference of top-up spending.
    """
    r=requests[["id","category","merchant","amount","reason","review_note"]].rename(columns={"id":"request_id","amount":"requested_amount"})
    p=payments.merge(r,on="request_id",how="left",validate="many_to_one")
    p["related_item"]=p.request_id
    p["payment_type"]=p.method.map({"Merchant UPI":"Direct merchant payment","Card top-up":"Trip wallet funding","Driver bank transfer":"Trip wallet funding"}).fillna("Other recorded payment")
    # Link only explicit recorded references, and distinguish links from inferred use of a top-up.
    refs=expenses[expenses.reference.fillna("").ne("")].groupby(["trip_id","reference"],dropna=False).agg(linked_expenses=("id","count"),linked_expense_amount=("amount","sum")).reset_index()
    p=p.merge(refs,on=["trip_id","reference"],how="left")
    p["linked_expenses"]=p.linked_expenses.fillna(0).astype(int)
    p["linked_expense_amount"]=p.linked_expense_amount.fillna(0)
    p["event_id"]=p.id
    cols=["event_id","reference","related_item","trip_id","driver","plate","category","merchant","amount","requested_amount","method","payment_type","status","created_at","reason","review_note","linked_expenses","linked_expense_amount"]
    rb=reimbursements[reimbursements.status.eq("Approved")].copy()
    rb["event_id"]="RB-"+rb.expense_id.astype(str)
    rb["related_item"]=rb.expense_id
    rb["requested_amount"]=rb.amount
    rb["method"]="Reimbursement transfer"
    rb["payment_type"]="Driver reimbursement"
    rb["status"]=SETTLED
    rb["created_at"]=rb.reviewed_at
    rb["reason"]=rb.note
    rb["linked_expenses"]=1
    rb["linked_expense_amount"]=rb.amount
    # Keep recorded timestamps; no invented dates. Empty approved claim dates sort last.
    frames=[f[cols] for f in (p,rb) if not f.empty]
    combined=pd.concat(frames,ignore_index=True) if frames else p[cols].iloc[:0].copy()
    return combined.sort_values("created_at",ascending=False,na_position="last").reset_index(drop=True)

def payment_summary(events):
    settled=events[events.status.eq(SETTLED)]
    def total(kind):return float(settled.loc[settled.payment_type.eq(kind),"amount"].sum())
    return {"total":float(settled.amount.sum()),"count":len(settled),"direct":total("Direct merchant payment"),
            "wallet":total("Trip wallet funding"),"reimbursed":total("Driver reimbursement")}

def expense_summary(expenses):
    self_funded=expenses.source.eq("Self Fund")
    return {"total":float(expenses.amount.sum()),"wallet":float(expenses.loc[~self_funded,"amount"].sum()),
            "self_funded":float(expenses.loc[self_funded,"amount"].sum()),
            "open_reimbursement":float(expenses.loc[self_funded & expenses.reimbursement_status.isin(OPEN),"amount"].sum()),
            "approved_reimbursement":float(expenses.loc[self_funded & expenses.reimbursement_status.eq("Approved"),"amount"].sum()),
            "count":len(expenses)}

def reconciliation(trips,requests,reimbursements):
    """Full-life trip figures with closure readiness based on existing database rules."""
    t=trips.copy()
    r=requests[requests.status.isin(OPEN)].groupby("trip_id").agg(open_requests=("id","count"),open_request_amount=("amount","sum"))
    rb=reimbursements[reimbursements.status.isin(OPEN)].groupby("trip_id").agg(open_claims=("expense_id","count"),open_claim_amount=("amount","sum"))
    t=t.merge(r,left_on="id",right_index=True,how="left").merge(rb,left_on="id",right_index=True,how="left")
    for col in ("open_requests","open_claims"):
        t[col]=t[col].fillna(0).astype(int)
    for col in ("open_request_amount","open_claim_amount"):
        t[col]=t[col].fillna(0.0)
    t["total_funds"]=t.budget+t.emergency_funding
    t["readiness"]=t.apply(lambda row: "Completed" if row.status!="Active" else "Action required" if row.open_requests+row.open_claims else "Ready to close",axis=1)
    return t

def audit_events(audit,trips,requests,expenses,payments,drivers):
    """Join exact record IDs to a trip, preserving original audit records and actor values."""
    ids={str(t):str(t) for t in trips.id}
    for frame,key in ((requests,"id"),(expenses,"id"),(payments,"id"),(payments,"reference")):
        ids.update({str(k):str(v) for k,v in zip(frame[key],frame.trip_id) if pd.notna(k) and k!=""})
    out=audit.copy()
    out["trip_id"]=out.item.astype(str).map(ids).fillna("")
    trip_meta=trips.set_index("id")[["driver","plate"]].to_dict("index")
    out["vehicle"]=out.trip_id.map(lambda x:trip_meta.get(x,{}).get("plate",""))
    actor=drivers.set_index("id").name.to_dict()
    out["performed_by"]=out.actor.map(lambda x:f"{actor[x]} ({x})" if x in actor else "Finance (legacy role)" if x=="Finance" else x)
    def kind(action):
        if action in ("Request submitted","Approved","Rejected","Held"):return "Emergency requests"
        if action.startswith("Reimbursement"):return "Reimbursements"
        if action.startswith("Trip"):return "Trips & reconciliation"
        if action=="Expense recorded":return "Expenses"
        if action=="Finance enquiry":return "Finance enquiries"
        if "account" in action.lower():return "Accounts"
        return "System / other"
    out["event_type"]=out.action.map(kind)
    return out
