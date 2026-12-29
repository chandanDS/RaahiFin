"""Explainable risk checks, optional local OCR / QR, synthetic estimates."""
import re, json, hashlib, io, shutil, subprocess, tempfile
from pathlib import Path
from PIL import Image
import pandas as pd
import numpy as np
import data as db

def extract_document(raw):
    result={"source":"Manual entry","text":"","invoice":"","amount":None,"merchant":"","vehicle":"","qr":"","warning":""}
    if not raw: return result
    try:
        img=Image.open(io.BytesIO(raw)).convert("RGB")
        if img.width*img.height>25_000_000: raise ValueError("Image is too large.")
        if shutil.which("tesseract"):
            with tempfile.TemporaryDirectory() as tmp:
                p=Path(tmp)/"invoice.png"; img.save(p)
                proc=subprocess.run(["tesseract",str(p),"stdout","--psm","6"],capture_output=True,text=True,timeout=20,check=True)
                txt=proc.stdout; result.update(source="Local OCR",text=txt)
                lines=[x.strip() for x in txt.splitlines() if x.strip()]
                if lines: result["merchant"]=lines[0]
                match=re.search(r"(?:invoice|bill)\s*(?:no\.?|#|:)?\s*[:#]?\s*([A-Z0-9][A-Z0-9/-]+)",txt,re.I)
                if match: result["invoice"]=match[1]
                match=re.search(r"(?:grand\s*total|total\s*amount|amount\s*due|total)\s*[:\-]?\s*(?:INR|Rs\.?|₹)?\s*([\d,]+(?:\.\d{1,2})?)",txt,re.I)
                if match: result["amount"]=float(match[1].replace(",",""))
                match=re.search(r"\b[A-Z]{2}\s*\d{2}\s*[A-Z]{1,3}\s*\d{4}\b",txt,re.I)
                if match: result["vehicle"]=match[0].upper()
        else: result["warning"]="Tesseract not installed; enter extracted values manually."
    except Exception as exc: result["warning"]=f"Extraction unavailable: {type(exc).__name__}. Manual review required."
    return result

def decode_qr(raw):
    if not raw: return "", "No QR image supplied."
    try:
        import cv2
        arr=np.frombuffer(raw,np.uint8)
        im=cv2.imdecode(arr,cv2.IMREAD_GRAYSCALE)
        if im is None: return "", "Invalid image."
        value,_,_=cv2.QRCodeDetector().detectAndDecode(im)
        if not value: return "", "No readable QR found."
        from urllib.parse import urlparse,parse_qs
        url=urlparse(value)
        if url.scheme.lower()!="upi": return "", "QR is not a UPI payment URI."
        return parse_qs(url.query).get("pa",[""])[0], "Decoded QR payload only; beneficiary not independently verified."
    except ImportError: return "", "OpenCV not installed. Enter UPI ID manually."
    except Exception: return "", "Unable to decode QR. Manual review needed."

def assess(trip_id,merchant_id,category,amount,invoice,raw,extracted,upi,*,owner_id=db.DEFAULT_OWNER):
    t=db.trips_df(owner_id).set_index("id").loc[trip_id]
    m=db.query("SELECT * FROM merchants WHERE id=? AND owner_id=?",(merchant_id,owner_id)).iloc[0]
    doc_hash=hashlib.sha256(raw).hexdigest() if raw else ""
    checks=[]
    def add(name,pts,detail):
        checks.append({"check":name,"points":pts,"severity":"High" if pts>=20 else "Review" if pts>0 else "Low","detail":detail})
    duplicate=bool(invoice and (db.scalar("SELECT COUNT(*) FROM requests q JOIN trips t ON t.id=q.trip_id WHERE t.owner_id=? AND q.merchant_id=? AND q.invoice=? AND q.status!='Rejected'",(owner_id,merchant_id,invoice)) or db.scalar("SELECT COUNT(*) FROM expenses e JOIN trips t ON t.id=e.trip_id WHERE t.owner_id=? AND e.merchant_id=? AND e.invoice=?",(owner_id,merchant_id,invoice))))
    if doc_hash: duplicate=duplicate or bool(db.scalar("SELECT COUNT(*) FROM requests q JOIN trips t ON t.id=q.trip_id WHERE t.owner_id=? AND q.document_hash=? AND q.status!='Rejected'",(owner_id,doc_hash)) or db.scalar("SELECT COUNT(*) FROM expenses e JOIN trips t ON t.id=e.trip_id WHERE t.owner_id=? AND e.document_hash=?",(owner_id,doc_hash)))
    add("Duplicate evidence",50 if duplicate else 0,"Existing invoice number or identical file" if duplicate else "No matching invoice or file hash found")
    a=extracted.get("amount")
    add("Invoice amount",15 if a is None else 25 if abs(float(a)-amount)>max(10,amount*.02) else 0,"No independently extracted amount" if a is None else f"Document INR {float(a):,.0f} vs request INR {amount:,.0f}")
    add("Merchant profile",0 if m.verified else 15,"Known in directory; not externally verified" if m.verified else "Merchant details marked for checking in directory")
    document_merchant=str(extracted.get("merchant") or "").strip()
    words=lambda x:set(re.findall(r"[a-z0-9]+",str(x).lower()))
    wm=words(m["name"]); wd=words(document_merchant)
    similarity=len(wm & wd)/max(len(wm | wd),1)
    add("Document merchant",0 if similarity>=.65 else 12 if document_merchant else 5,"Document: "+(document_merchant or "not extracted")+" | Directory: "+m["name"])
    location=str(extracted.get("incident_city") or "").strip()
    add("Reported location",0 if location and location.casefold()==str(m.city).casefold() else 10 if location else 5,"Reported: "+(location or "not supplied")+" | Directory city: "+m.city+" (self-reported, not GPS)")
    add("QR consistency",0 if upi and upi.lower()==m.upi.lower() else 20 if upi else 8,"Matches stored non-payable UPI ID (not bank verification)" if upi and upi.lower()==m.upi.lower() else "QR / merchant ID mismatch" if upi else "QR absent")
    if extracted.get("qr_source")=="Manual entry": add("QR source",5,"UPI manually entered; no decoded QR evidence")
    vehicle=extracted.get("vehicle","")
    norm=lambda x:re.sub(r"\s+","",str(x)).upper()
    add("Vehicle match",0 if vehicle and norm(vehicle)==norm(t.plate) else 12 if vehicle else 5,"Document vehicle: "+(vehicle or "not available"))
    hist=db.query("SELECT e.amount FROM expenses e JOIN trips t ON t.id=e.trip_id WHERE t.owner_id=? AND e.category=?",(owner_id,category)).amount
    p90=float(hist.quantile(.90)) if len(hist) else 5000
    add("Cost benchmark",15 if amount>p90*2 else 8 if amount>p90 else 0,f"Synthetic category 90th percentile INR {p90:,.0f}")
    recent=db.scalar("SELECT COUNT(*) FROM requests WHERE trip_id=? AND status IN ('Pending','Held')",(trip_id,))
    add("Repeat requests",10 if recent>=2 else 0,f"{recent} open requests for trip")
    if extracted.get("source")!="Local OCR": add("Evidence source",8,"Manual or synthetic fields; authenticity not proven")
    return min(100,sum(c["points"] for c in checks)), checks, doc_hash

def predict_budget(distance,mileage,diesel,tolls,days,risk_age):
    fuel=distance/mileage*diesel
    allowance=days*750
    maintenance=distance*(1.2+risk_age*.18)
    base=fuel+tolls+allowance+maintenance
    return {"Fuel":fuel,"Tolls":tolls,"Driver allowance":allowance,"Maintenance reserve":maintenance,"Contingency":base*.10}

def credit_profile(trips,requests,expenses):
    """Illustrative rule score, not a lender credit score."""
    completed=trips[trips.status=="Completed"]
    adherence=float((completed.spent<=completed.budget+completed.emergency_funding).mean()) if len(completed) else 0
    high=float((requests.risk>=60).mean()) if len(requests) else 0
    utilization=float((trips.status=="Active").mean())
    components={"Budget adherence":round(adherence*35,1),"Low high-risk claim share":round((1-high)*30,1),"Trip history depth":round(min(len(completed)/150,1)*20,1),"Active operations":round(min(utilization/.30,1)*15,1)}
    return round(sum(components.values())),components

def driver_merchant_signals(requests):
    """Same ID pair, not name; excludes NA, where no real merchant is recorded."""
    cols=["driver_id","driver","merchant_id","merchant","requests","driver_total","share_pct","total_claims","high_claims","last_request","action"]
    r=requests[requests.merchant.ne("NA")].copy()
    if r.empty:return pd.DataFrame(columns=cols)
    p=r.groupby(["driver_id","driver","merchant_id","merchant"],as_index=False).agg(
        requests=("id","count"),total_claims=("amount","sum"),
        high_claims=("risk",lambda x:int((x>=60).sum())),last_request=("created_at","max"))
    n=r.groupby("driver_id").id.count()
    p["driver_total"]=p.driver_id.map(n)
    p["share_pct"]=(p.requests/p.driver_total*100).round(0).astype(int)
    p=p[p.requests>=2].copy()
    p["action"]=np.where(p.high_claims>0,"Check repeated high-risk requests","Check repeat visits if unexpected")
    return p[cols].sort_values(["high_claims","requests","total_claims"],ascending=False)

def expense_outliers(expenses,trips,min_history=20,*,reference_expenses=None,reference_trips=None):
    """Flag expenses above the historical high-end amount, not proof of fraud."""
    ref_e=expenses if reference_expenses is None else reference_expenses
    ref_t=trips if reference_trips is None else reference_trips
    hist=ref_e[ref_e.trip_id.isin(ref_t.loc[ref_t.status.eq("Completed"),"id"])]
    stats=hist.groupby("category").amount.agg(history_count="count",typical="median",usual_high=lambda a:a.quantile(.95)).reset_index()
    e=expenses.merge(stats,on="category",how="left")
    eligible=e.history_count.fillna(0)>=min_history
    e=e.loc[eligible & (e.amount>e.usual_high)].copy()
    e["extra_amount"]=(e.amount-e.usual_high).round(2)
    e["extra_pct"]=((e.amount/e.usual_high.clip(lower=.01)-1)*100).round(0)
    e["action"]=np.where(e.extra_pct>=50,"Check bill and reason first","Ask why it cost more")
    return e.sort_values(["extra_amount","extra_pct"],ascending=False),stats

def driver_merchant_visits(expenses):
    """Repeated spend across distinct trips; separate from emergency requests."""
    cols=["driver_id","driver","merchant_id","merchant","trips","expenses_booked","total_spent","share_pct"]
    e=expenses[expenses.merchant.ne("NA") & expenses.merchant_id.notna()]
    if e.empty:return pd.DataFrame(columns=cols)
    p=e.groupby(["driver_id","driver","merchant_id","merchant"],as_index=False).agg(
        trips=("trip_id","nunique"),expenses_booked=("id","count"),total_spent=("amount","sum"))
    total=e.groupby("driver_id").amount.sum()
    p["share_pct"]=(100*p.total_spent/p.driver_id.map(total).clip(lower=.01)).round(1)
    return p.loc[p.trips>=2,cols].sort_values(["trips","total_spent"],ascending=False)

def merchant_review_summary(merchants,expenses,requests):
    """Separate sample directory status, risk warnings and actual booked spend."""
    agg=expenses.groupby("merchant_id",as_index=False).agg(
        transactions=("id","count"),spend=("amount","sum"),
        avg_amount=("amount","mean"),drivers_using=("driver_id","nunique")).rename(columns={"merchant_id":"id"})
    cr=requests.groupby("merchant_id",as_index=False).agg(
        claims=("id","count"),avg_claim_risk=("risk","mean"),
        high_claims=("risk",lambda x:int((x>=60).sum()))).rename(columns={"merchant_id":"id"})
    m=merchants[merchants.category.ne("NA")].merge(agg,on="id",how="left").merge(cr,on="id",how="left")
    measures=["transactions","spend","avg_amount","drivers_using","claims","avg_claim_risk","high_claims"]
    m[measures]=m[measures].fillna(0)
    for col in ("transactions","drivers_using","claims","high_claims"):
        m[col]=m[col].astype(int)
    m["share_pct"]=(m.spend/max(m.spend.sum(),1)*100).round(1)
    directory_warning=m.verified.ne(1)
    claim_warning=m.high_claims.gt(0)
    m["needs_review"]=directory_warning | claim_warning
    m["action"]=np.select([directory_warning & claim_warning,directory_warning,claim_warning,m.transactions.eq(0)],
        ["Confirm details and review requests","Confirm merchant details","Review high-risk requests","No booked expenses yet"],
        default="No current warning")
    return m

def intelligence_scope(trips,expenses,requests,*,vehicle_id=None,driver_id=None):
    """Use trip IDs to keep financial analytics measures in the same selected scope."""
    t=trips.copy()
    if vehicle_id is not None:
        t=t[t.vehicle_id.eq(vehicle_id)]
    if driver_id is not None:
        t=t[t.driver_id.eq(driver_id)]
    trip_ids=set(t.id)
    return t.copy(),expenses[expenses.trip_id.isin(trip_ids)].copy(),requests[requests.trip_id.isin(trip_ids)].copy()


def entity_spend_summary(trips,requests,dimension):
    """Explainable vehicle/driver results, with high-risk counts tied to the same trip set."""
    if dimension=="Fleet details":
        entity,label="vehicle_id","plate"
    elif dimension=="Driver details":
        entity,label="driver_id","driver"
    else:
        raise ValueError("Choose Fleet details or Driver details")
    t=trips.copy()
    t["active_count"]=t.status.eq("Active").astype(int)
    t["over_budget"]=t.spent.gt(t.budget+t.emergency_funding).astype(int)
    t["completed_amount"]=np.where(t.status.eq("Completed"),t.spent,0)
    t["completed_km"]=np.where(t.status.eq("Completed"),t.km,0)
    result=t.groupby([entity,label],as_index=False).agg(
        trips=("id","count"),active_trips=("active_count","sum"),
        total_spent=("spent","sum"),over_budget_trips=("over_budget","sum"),
        completed_spent=("completed_amount","sum"),completed_km=("completed_km","sum"))
    r=requests[requests.risk.ge(60)].merge(t[["id",entity]],left_on="trip_id",right_on="id",how="inner",suffixes=("", "_trip"))
    group_key=entity+"_trip" if entity in requests.columns else entity
    counts=r.groupby(group_key).size()
    result["high_risk_requests"]=result[entity].map(counts).fillna(0).astype(int)
    result["cost_per_km"]=result.completed_spent/result.completed_km.where(result.completed_km.gt(0))
    return result.sort_values(["total_spent",entity],ascending=[False,True])


def comparable_trip_history(trips,origin,destination,distance,planned_budget,*,min_examples=3):
    """Return scoped completed-trip examples. Prefer same-route, similar-distance trips.
    No model is extrapolated from a thin selection, and coverage is descriptive only.
    """
    h=trips[trips.status.eq("Completed") & trips.km.gt(0) & trips.spent.gt(0)].copy()
    close=h[h.km.between(distance*.8,distance*1.2)]
    same=close[close.origin.str.casefold().eq(str(origin).casefold()) & close.destination.str.casefold().eq(str(destination).casefold())]
    if len(same)>=min_examples or len(close)<min_examples and not same.empty:
        sample=same;match="Same route, similar distance"
    else:
        sample=close;match="Similar distance, any route"
    sample=sample.sort_values("start_date",ascending=False)
    count=len(sample)
    result={"trips":sample,"match":match,"count":count,"enough":count>=min_examples,
            "typical":None,"usual_high":None,"usual_low":None,"covered":None,"gap":None}
    if count>=min_examples:
        a=sample.spent
        result.update(typical=float(a.median()),usual_low=float(a.quantile(.25)),
                      usual_high=float(a.quantile(.75)),covered=int(a.le(planned_budget).sum()),
                      gap=float(planned_budget-a.median()))
    return result
