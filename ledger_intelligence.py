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

def audit_events(audit,trips,requests,expenses,payments,drivers,*,reimbursements=None,applications=None,accounts=None):
    """Resolve related records by *event type and exact ID* in the current business.

    The audit row is the historical event. Related records are read-only current
    context, and can have changed after the event. Never infer missing references
    from free-form audit notes, match unrelated tables by a coincidentally equal
    ID, or rewrite original audit data.
    """
    def clean(value):
        return "" if value is None or pd.isna(value) else str(value).strip()

    def index(frame,key,trip_linked=False):
        if frame is None or key not in frame:return {}
        return {clean(row[key]):row for row in frame.to_dict("records")
                if clean(row[key]) and (not trip_linked or clean(row.get("trip_id")) in trip_by_id)}

    trip_by_id=index(trips,"id")
    request_by_id=index(requests,"id",True)
    expense_by_id=index(expenses,"id",True)
    payment_by_id=index(payments,"id",True)
    # A payment reference is usable only when it is present and unambiguous.
    payment_by_ref={}
    ambiguous=set()
    for row in payment_by_id.values():
        ref=clean(row.get("reference"))
        if not ref:continue
        if ref in payment_by_ref:ambiguous.add(ref)
        else:payment_by_ref[ref]=row
    for ref in ambiguous:payment_by_ref.pop(ref,None)
    claim_by_id=index(reimbursements,"expense_id",True)
    application_by_id=index(applications,"id")
    account_by_id=index(accounts,"username")
    driver_by_id=index(drivers,"id")

    def kind(action):
        if action in ("Request submitted","Approved","Rejected","Held"):return "Emergency requests"
        if action.startswith("Reimbursement"):return "Reimbursements"
        if action.startswith("Trip"):return "Trips & reconciliation"
        if action=="Expense recorded":return "Expenses"
        if action in ("Payment recorded","Payment settled","Simulated payment settled"):return "Payments"
        if action=="Finance enquiry":return "Finance enquiries"
        if action in ("Account created","Team account created"):return "Accounts"
        return "System / other"

    def relate(event):
        action=clean(event.get("action"));ref=clean(event.get("item"));event_type=kind(action)
        result=dict(event_type=event_type,related_record="Related record unavailable",
                    record_type="Not resolved",related_reference="",link_status="Reference unavailable",
                    trip_id="",vehicle="",driver="",route="",related_party="",current_status="",
                    amount_label="",linked_amount=None,funding_source="",payment_reference="",
                    activity_detail=clean(event.get("detail")).replace("INR ","₹"))
        row=None
        trip_id=""
        if action in ("Workspace initialized","Demo initialized") and ref=="SYSTEM":
            result.update(related_record="Transport workspace initialization",record_type="Workspace setup",
                          link_status="Workspace event")
            return result
        if event_type=="Emergency requests":
            row=request_by_id.get(ref)
            if row:
                result.update(record_type="Emergency funding request",related_record="Emergency request · "+(clean(row.get("category")) or "Expense"),
                              amount_label="Requested amount",linked_amount=row.get("amount"),
                              related_party=clean(row.get("merchant")),current_status=clean(row.get("status")),
                              funding_source=clean(row.get("method")))
        elif event_type=="Expenses":
            row=expense_by_id.get(ref)
            if row:
                result.update(record_type="Recorded expense",related_record="Expense · "+(clean(row.get("category")) or "General expense"),
                              amount_label="Expense amount",linked_amount=row.get("amount"),related_party=clean(row.get("merchant")),
                              funding_source=clean(row.get("source")),payment_reference=clean(row.get("reference")))
        elif event_type=="Reimbursements":
            expense=expense_by_id.get(ref);claim=claim_by_id.get(ref)
            # Older rows may reference the underlying self-funded expense even
            # if the claim is no longer available. Keep any verified expense link.
            if expense and (claim or clean(expense.get("source"))=="Self Fund"):
                row=expense
                result.update(record_type="Self-funded claim",related_record="Self-funded claim · "+(clean(expense.get("category")) or "Expense"),
                              amount_label="Claim amount",linked_amount=(claim or expense).get("amount"),
                              related_party=clean(expense.get("merchant")),current_status=clean(claim.get("status")) if claim else clean(expense.get("reimbursement_status")),
                              funding_source="Self Fund",payment_reference=clean(claim.get("reference")) if claim else "")
        elif event_type=="Trips & reconciliation":
            row=trip_by_id.get(ref)
            if row:
                trip_id=ref
                route=" → ".join(x for x in (clean(row.get("origin")),clean(row.get("destination"))) if x)
                result.update(record_type="Trip",related_record="Trip · "+(route or "Transport trip"),
                              amount_label="Initial trip allocation",linked_amount=row.get("budget"),current_status=clean(row.get("status")))
        elif event_type=="Payments":
            row=payment_by_id.get(ref) or payment_by_ref.get(ref)
            if row:
                result.update(record_type="Simulated payment",related_record="Payment · "+(clean(row.get("method")) or "Recorded transfer"),
                              amount_label="Payment amount",linked_amount=row.get("amount"),current_status=clean(row.get("status")),
                              funding_source=clean(row.get("method")),payment_reference=clean(row.get("reference")))
        elif event_type=="Finance enquiries":
            row=application_by_id.get(ref)
            if row:
                result.update(record_type="Finance enquiry",related_record="Finance enquiry · "+(clean(row.get("product")) or "Financing"),
                              amount_label="Enquiry amount",linked_amount=row.get("amount"),current_status=clean(row.get("status")))
        elif event_type=="Accounts":
            row=account_by_id.get(ref)
            if row:
                result.update(record_type="Account",related_record=(clean(row.get("role")) or "Team")+" account · "+(clean(row.get("display_name")) or ref))
        if row is None:
            # Missing or unknown records stay honest; the raw ID remains
            # in the original item column for inspection and CSV export.
            return result
        trip_id=trip_id or clean(row.get("trip_id"))
        if trip_id in trip_by_id:
            t=trip_by_id[trip_id]
            result.update(trip_id=trip_id,vehicle=clean(t.get("plate")),driver=clean(t.get("driver")),
                          route=" → ".join(x for x in (clean(t.get("origin")),clean(t.get("destination"))) if x),
                          link_status="Linked trip record")
        else:
            result["link_status"]="Linked business record"
        result["related_reference"]=ref
        return result

    out=audit.copy()
    resolved=[relate(e) for e in out.to_dict("records")]
    columns=["event_type","related_record","record_type","related_reference","link_status","trip_id","vehicle",
             "driver","route","related_party","current_status","amount_label","linked_amount","funding_source","payment_reference","activity_detail"]
    context=pd.DataFrame(resolved,index=out.index,columns=columns)
    for col in columns:out[col]=context[col]
    def performer(value):
        v=clean(value)
        if v in driver_by_id:return f"{clean(driver_by_id[v].get('name'))} ({v})"
        if v=="Finance":return "Finance (legacy role)"
        return v or "Not recorded"
    out["performed_by"]=out.actor.map(performer)
    return out
