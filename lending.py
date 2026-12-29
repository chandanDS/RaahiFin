"""Simulated finance marketplace. All access and transitions are role/tenant scoped.
No lender APIs, live underwriting, bank transfer, bureau or external KYC calls.
"""
from datetime import date, timedelta
import calendar, json, math
import pandas as pd
import data as db
import auth
import intelligence as ai
from proofs import validate_documents

PRODUCTS=("Working capital","Bill discounting","Fuel credit")
STAGES=("Enquiry recorded","Awaiting routing","Routed","Under review","Documents requested","Documents submitted","Offer issued","Offer accepted","Lender declined","Offer declined","Disbursed","Closed","Withdrawn")
ROUTABLE=("Awaiting routing","Lender declined","Offer declined")
REVIEW_STATES=("Routed","Under review","Documents requested","Documents submitted")
DOC_TYPES=("Business registration / KYC","Bank statement","GST / financial statement","Freight invoice / proof of delivery","Other supporting document")
CHECKS=("Business information reviewed","Financial information reviewed","Operating profile reviewed","Product / invoice terms reviewed")
DEMO_PARTNERS=(
    ("LP-001","Setu Meridian Capital","NBFC","Aditi Mehta","Bengaluru",PRODUCTS,10000,5000000,"lender.setu"),
    ("LP-002","Kavach Route Finance","NBFC","Rahul Desai","Mumbai",("Bill discounting","Fuel credit","Working capital"),10000,3000000,"lender.kavach"),
)

def init():
    with db.connect() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS lender_partners(
          id TEXT PRIMARY KEY,name TEXT NOT NULL,kind TEXT NOT NULL,contact TEXT NOT NULL,
          city TEXT NOT NULL,products TEXT NOT NULL,min_amount REAL NOT NULL,max_amount REAL NOT NULL,
          status TEXT NOT NULL,created_at TEXT NOT NULL,review_note TEXT NOT NULL DEFAULT '');
        CREATE TABLE IF NOT EXISTS lending_cases(
          application_id TEXT PRIMARY KEY REFERENCES applications(id),
          consent_at TEXT NOT NULL DEFAULT '',consent_by TEXT NOT NULL DEFAULT '',
          partner_id TEXT REFERENCES lender_partners(id),snapshot TEXT NOT NULL DEFAULT '{}',
          review_checks TEXT NOT NULL DEFAULT '[]',updated_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS lending_events(
          id TEXT PRIMARY KEY,application_id TEXT NOT NULL REFERENCES applications(id),
          partner_id TEXT,at TEXT NOT NULL,actor_role TEXT NOT NULL,actor TEXT NOT NULL,
          action TEXT NOT NULL,detail TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS lending_cases_partner ON lending_cases(partner_id);
        CREATE INDEX IF NOT EXISTS lending_events_case ON lending_events(application_id,at);
        CREATE TABLE IF NOT EXISTS lending_documents(
          id TEXT PRIMARY KEY,application_id TEXT NOT NULL REFERENCES applications(id),partner_id TEXT NOT NULL REFERENCES lender_partners(id),
          category TEXT NOT NULL,request_note TEXT NOT NULL,status TEXT NOT NULL,created_at TEXT NOT NULL,
          file_name TEXT NOT NULL DEFAULT '',mime TEXT NOT NULL DEFAULT '',sha256 TEXT NOT NULL DEFAULT '',
          content BLOB,owner_note TEXT NOT NULL DEFAULT '',review_note TEXT NOT NULL DEFAULT '');
        CREATE TABLE IF NOT EXISTS lending_offers(
          id TEXT PRIMARY KEY,application_id TEXT NOT NULL REFERENCES applications(id),partner_id TEXT NOT NULL REFERENCES lender_partners(id),
          product TEXT NOT NULL,amount REAL NOT NULL,annual_rate REAL NOT NULL,tenure_days INTEGER NOT NULL,
          processing_fee REAL NOT NULL,terms TEXT NOT NULL,status TEXT NOT NULL,created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS lending_loans(
          id TEXT PRIMARY KEY,application_id TEXT NOT NULL UNIQUE REFERENCES applications(id),offer_id TEXT NOT NULL UNIQUE REFERENCES lending_offers(id),
          partner_id TEXT NOT NULL REFERENCES lender_partners(id),draw REAL NOT NULL,net_disbursed REAL NOT NULL,
          total_due REAL NOT NULL,disbursed_at TEXT NOT NULL,reference TEXT NOT NULL UNIQUE,status TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS lending_installments(
          loan_id TEXT NOT NULL REFERENCES lending_loans(id),seq INTEGER NOT NULL,due_date TEXT NOT NULL,
          amount REAL NOT NULL,paid REAL NOT NULL DEFAULT 0,PRIMARY KEY(loan_id,seq));
        CREATE TABLE IF NOT EXISTS lending_repayments(
          id TEXT PRIMARY KEY,loan_id TEXT NOT NULL REFERENCES lending_loans(id),amount REAL NOT NULL,
          at TEXT NOT NULL,reference TEXT NOT NULL UNIQUE,note TEXT NOT NULL);
        """)
        c.execute("BEGIN IMMEDIATE")
        for pid,name,kind,contact,city,products,minimum,maximum,login in DEMO_PARTNERS:
            if not c.execute("SELECT 1 FROM lender_partners WHERE id=?",(pid,)).fetchone():
                c.execute("INSERT INTO lender_partners VALUES (?,?,?,?,?,?,?,?,?,?,?)",(pid,name,kind,contact,city,json.dumps(products),minimum,maximum,"Active",db.now(),"Fictional POC partner; simulated onboarding"))
            if not c.execute("SELECT 1 FROM portal_accounts WHERE username=?",(login,)).fetchone():
                # Never shadow a pre-existing custom transport identity.
                if not c.execute("SELECT 1 FROM accounts WHERE username=?",(login,)).fetchone():
                    auth.create_portal_account(c,login,auth.DEMO_PASSWORD,contact,"Lender",pid)
        if not c.execute("SELECT 1 FROM portal_accounts WHERE username='admin.raahifin'").fetchone():
            if not c.execute("SELECT 1 FROM accounts WHERE username='admin.raahifin'").fetchone():
                auth.create_portal_account(c,"admin.raahifin",auth.DEMO_PASSWORD,"RaahiFin Operations","OurAdmin")
        # Old enquiries enter the new queue without consent or automatic sharing.
        c.execute("INSERT OR IGNORE INTO lending_cases(application_id,updated_at) SELECT id,created_at FROM applications")

def _actor(username,*roles):
    a=auth.identity(username)
    if not a or a["role"] not in roles:raise ValueError("This action is not permitted for your role.")
    return a

def _partner(c,actor):
    p=c.execute("SELECT * FROM lender_partners WHERE id=?",(actor.get("partner_id"),)).fetchone()
    if not p or p["status"] not in ("Active","Paused"):raise ValueError("Partner onboarding has not been approved.")
    return p

def _case(c,case_id):
    r=c.execute("""SELECT a.*,lc.consent_at,lc.consent_by,lc.partner_id,lc.snapshot,lc.review_checks,lc.updated_at
        FROM applications a JOIN lending_cases lc ON lc.application_id=a.id WHERE a.id=?""",(case_id,)).fetchone()
    if not r:raise ValueError("Enquiry not found.")
    return r

def _access(c,a,case_id,allowed=()):
    r=_case(c,case_id)
    if a["role"]=="Lender":
        _partner(c,a)
        if r["partner_id"]!=a["partner_id"] or not r["consent_at"]:raise ValueError("This enquiry is not assigned to your institution.")
    elif a["role"]=="Transport Owner":
        if r["owner_id"]!=a["owner_id"]:raise ValueError("This enquiry does not belong to your business.")
    elif a["role"]!="OurAdmin":raise ValueError("Access denied.")
    if allowed and r["status"] not in allowed:raise ValueError(f"Action unavailable at status: {r['status']}.")
    return r

def _event(c,r,a,action,detail,partner=None):
    c.execute("INSERT INTO lending_events VALUES (?,?,?,?,?,?,?,?)",
              (db.uid("LE"),r["id"],partner if partner is not None else r["partner_id"],db.now(),a["role"],a["username"],action,str(detail)))
    c.execute("UPDATE lending_cases SET updated_at=? WHERE application_id=?",(db.now(),r["id"]))

def _status(c,r,a,status,detail="",partner=None):
    c.execute("UPDATE applications SET status=? WHERE id=?",(status,r["id"]))
    _event(c,r,a,status,detail,partner)

def _finite(value):
    try:x=float(value)
    except (ValueError,TypeError):raise ValueError("Enter a valid amount.")
    if not math.isfinite(x):raise ValueError("Enter a finite amount.")
    return x

def submit(username,product,amount,tenure,details):
    a=_actor(username,"Transport Owner")
    if product not in PRODUCTS or _finite(amount)<=0 or not 1<=int(tenure)<=1080:raise ValueError("Invalid finance product, amount or tenure.")
    case_id=db.apply_finance(product,amount,tenure,details,owner_id=a["owner_id"])
    with db.connect() as c:
        c.execute("INSERT OR IGNORE INTO lending_cases(application_id,updated_at) VALUES (?,?)",(case_id,db.now()))
        _event(c,_case(c,case_id),a,"Enquiry recorded","Waiting for owner routing consent.")
    return case_id

def _snapshot(owner):
    o=db.owners_df().set_index("id").loc[owner]
    t=db.trips_df(owner);r=db.requests_df(owner);e=db.expense_df(owner)
    score,components=ai.credit_profile(t,r,e)
    receivables=db.query("SELECT amount FROM receivables WHERE owner_id=? AND status='Unpaid'",(owner,))
    return {"company":o["name"],"city":o["city"],"owner":o["owner_name"],"vehicles":int(o["vehicle_count"]),
            "completed_trips":int(t.status.eq("Completed").sum()),"active_trips":int(t.status.eq("Active").sum()),
            "recorded_spend":round(float(t.spent.sum()),2),"unpaid_invoices":round(float(receivables.amount.sum()),2),
            "high_risk_requests":int(r.risk.ge(60).sum()),"total_requests":int(len(r)),
            "score":int(score),"score_components":components}

def consent(username,case_id):
    a=_actor(username,"Transport Owner")
    snapshot=_snapshot(a["owner_id"])
    with db.connect() as c:
        c.execute("BEGIN IMMEDIATE");r=_access(c,a,case_id,("Enquiry recorded",))
        c.execute("UPDATE lending_cases SET consent_at=?,consent_by=?,snapshot=? WHERE application_id=?",(db.now(),a["username"],json.dumps(snapshot),case_id))
        _status(c,r,a,"Awaiting routing","Owner authorized sharing of this enquiry and limited operational profile with one assigned partner.")

def partners(username):
    a=_actor(username,"OurAdmin","Lender")
    if a["role"]=="OurAdmin":return db.query("SELECT * FROM lender_partners ORDER BY name")
    return db.query("SELECT * FROM lender_partners WHERE id=?",(a["partner_id"],))

def onboard(username,name,kind,contact,city,products,minimum,maximum,login,password):
    a=_actor(username,"OurAdmin");minimum=_finite(minimum);maximum=_finite(maximum)
    if not all(x.strip() for x in (name,contact,city)) or kind not in ("NBFC","Bank","Other financial partner"):raise ValueError("Enter partner name, type, contact and city.")
    if not products or not set(products)<=set(PRODUCTS) or minimum<=0 or maximum<minimum:raise ValueError("Invalid product or amount range.")
    with db.connect() as c:
        c.execute("BEGIN IMMEDIATE")
        if c.execute("SELECT 1 FROM lender_partners WHERE lower(name)=lower(?)",(name.strip(),)).fetchone():raise ValueError("Partner name already exists.")
        pid=db.uid("LP")
        c.execute("INSERT INTO lender_partners VALUES (?,?,?,?,?,?,?,?,?,?,?)",(pid,name.strip(),kind,contact.strip(),city.strip(),json.dumps(list(products)),minimum,maximum,"Pending review",db.now(),""))
        auth.create_portal_account(c,login,password,contact,"Lender",pid)
    return pid

def set_partner_status(username,pid,status,note):
    a=_actor(username,"OurAdmin")
    if status not in ("Active","Paused") or not note.strip():raise ValueError("Select a status and record the simulated review reason.")
    with db.connect() as c:
        c.execute("BEGIN IMMEDIATE")
        p=c.execute("SELECT status FROM lender_partners WHERE id=?",(pid,)).fetchone()
        if not p:raise ValueError("Partner not found.")
        if p["status"]=="Pending review" and status!="Active":raise ValueError("Complete onboarding first.")
        c.execute("UPDATE lender_partners SET status=?,review_note=? WHERE id=?",(status,note.strip(),pid))

def eligible_partners(username,case_id):
    a=_actor(username,"OurAdmin")
    with db.connect() as c:
        r=_access(c,a,case_id,ROUTABLE)
        if not r["consent_at"]:return []
        return [dict(p) for p in c.execute("SELECT * FROM lender_partners WHERE status='Active' AND min_amount<=? AND max_amount>=? ORDER BY name",(r["amount"],r["amount"])) if r["product"] in json.loads(p["products"]) and p["id"]!=r["partner_id"]]

def route(username,case_id,pid,note):
    a=_actor(username,"OurAdmin")
    if not note.strip():raise ValueError("Enter a routing reason.")
    with db.connect() as c:
        c.execute("BEGIN IMMEDIATE");r=_access(c,a,case_id,ROUTABLE)
        p=c.execute("SELECT * FROM lender_partners WHERE id=?",(pid,)).fetchone()
        if not r["consent_at"] or not p or pid==r["partner_id"] or p["status"]!="Active" or r["product"] not in json.loads(p["products"]) or not p["min_amount"]<=r["amount"]<=p["max_amount"]:
            raise ValueError("Partner is not eligible or owner consent is missing.")
        c.execute("UPDATE lending_cases SET partner_id=?,review_checks='[]' WHERE application_id=?",(pid,case_id))
        _status(c,r,a,"Routed",note.strip(),pid)

def cases(username):
    a=_actor(username,"OurAdmin","Lender","Transport Owner")
    sql="""SELECT a.id,a.owner_id,o.name company,a.product,a.amount,a.tenure,a.status,a.created_at,
        lc.consent_at,lc.partner_id,lp.name partner,lc.updated_at
        FROM applications a JOIN owners o ON o.id=a.owner_id JOIN lending_cases lc ON lc.application_id=a.id
        LEFT JOIN lender_partners lp ON lp.id=lc.partner_id"""
    if a["role"]=="Lender":
        with db.connect() as c:_partner(c,a)
        return db.query(sql+" WHERE lc.partner_id=? AND lc.consent_at!='' ORDER BY lc.updated_at DESC",(a["partner_id"],))
    if a["role"]=="Transport Owner":
        return db.query(sql+" WHERE a.owner_id=? ORDER BY lc.updated_at DESC",(a["owner_id"],))
    return db.query(sql+" ORDER BY lc.updated_at DESC")

def case_detail(username,case_id):
    a=_actor(username,"OurAdmin","Lender","Transport Owner")
    with db.connect() as c:
        r=dict(_access(c,a,case_id))
        r["details"]=json.loads(r["details"]);r["snapshot"]=json.loads(r["snapshot"]);r["review_checks"]=json.loads(r["review_checks"])
        p=c.execute("SELECT name FROM lender_partners WHERE id=?",(r["partner_id"],)).fetchone()
        r["partner"]=p[0] if p else "Not assigned"
        return r

def timeline(username,case_id):
    a=_actor(username,"OurAdmin","Lender","Transport Owner")
    with db.connect() as c:
        r=_access(c,a,case_id)
        sql="SELECT at,actor_role,action,detail FROM lending_events WHERE application_id=?"
        params=[case_id]
        if a["role"]=="Lender":sql+=" AND partner_id=?";params.append(a["partner_id"])
        return pd.read_sql_query(sql+" ORDER BY at,rowid",c,params=params)

def start_review(username,case_id):
    a=_actor(username,"Lender")
    with db.connect() as c:
        c.execute("BEGIN IMMEDIATE");r=_access(c,a,case_id,("Routed",))
        _status(c,r,a,"Under review","Lender started simulated review.")

def request_document(username,case_id,category,note):
    a=_actor(username,"Lender")
    if category not in DOC_TYPES or not note.strip():raise ValueError("Select the document type and enter instructions.")
    with db.connect() as c:
        c.execute("BEGIN IMMEDIATE");r=_access(c,a,case_id,("Under review","Documents requested","Documents submitted"))
        if c.execute("SELECT 1 FROM lending_documents WHERE application_id=? AND partner_id=? AND category=? AND status IN ('Requested','Submitted')",(case_id,a["partner_id"],category)).fetchone():raise ValueError("An open request for this document already exists.")
        did=db.uid("LD")
        c.execute("INSERT INTO lending_documents(id,application_id,partner_id,category,request_note,status,created_at) VALUES (?,?,?,?,?,?,?)",(did,case_id,a["partner_id"],category,note.strip(),"Requested",db.now()))
        _status(c,r,a,"Documents requested",category)
        return did

def documents(username,case_id):
    a=_actor(username,"OurAdmin","Lender","Transport Owner")
    with db.connect() as c:
        r=_access(c,a,case_id)
        # Only current lender sees its document requests and uploads; no raw contents in metadata.
        return pd.read_sql_query("SELECT id,category,request_note,status,file_name,owner_note,review_note,created_at FROM lending_documents WHERE application_id=? AND partner_id=? ORDER BY created_at",c,params=(case_id,r["partner_id"]))

def upload_document(username,case_id,doc_id,filename,content,note):
    a=_actor(username,"Transport Owner")
    normalized=validate_documents([(filename,content)])[0]
    name,mime,_,sha,raw=normalized
    if mime not in ("application/pdf","text/plain","image/png","image/jpeg","image/webp"):raise ValueError("Upload a fictional or redacted PDF, image or TXT document.")
    with db.connect() as c:
        c.execute("BEGIN IMMEDIATE");r=_access(c,a,case_id,("Documents requested","Documents submitted","Under review"))
        d=c.execute("SELECT * FROM lending_documents WHERE id=? AND application_id=? AND partner_id=?",(doc_id,case_id,r["partner_id"])).fetchone()
        if not d or d["status"] not in ("Requested","Needs resubmission"):raise ValueError("No open request for this document.")
        c.execute("UPDATE lending_documents SET status='Submitted',file_name=?,mime=?,sha256=?,content=?,owner_note=?,review_note='' WHERE id=?",(name,mime,sha,raw,note.strip(),doc_id))
        remaining=c.execute("SELECT 1 FROM lending_documents WHERE application_id=? AND partner_id=? AND status IN ('Requested','Needs resubmission')",(case_id,r["partner_id"])).fetchone()
        _status(c,r,a,"Documents requested" if remaining else "Documents submitted",d["category"]+" uploaded.")

def get_document(username,case_id,doc_id):
    a=_actor(username,"Lender","Transport Owner")
    with db.connect() as c:
        r=_access(c,a,case_id)
        d=c.execute("SELECT file_name,mime,content FROM lending_documents WHERE id=? AND application_id=? AND partner_id=?",(doc_id,case_id,r["partner_id"])).fetchone()
        if not d or not d["content"]:raise ValueError("Document is not available.")
        return tuple(d)

def review_document(username,case_id,doc_id,accepted,note):
    a=_actor(username,"Lender")
    if not note.strip():raise ValueError("Enter a review note.")
    with db.connect() as c:
        c.execute("BEGIN IMMEDIATE");r=_access(c,a,case_id,("Under review","Documents requested","Documents submitted"))
        d=c.execute("SELECT * FROM lending_documents WHERE id=? AND application_id=? AND partner_id=? AND status='Submitted'",(doc_id,case_id,a["partner_id"])).fetchone()
        if not d:raise ValueError("No submitted document to review.")
        status="Reviewed" if accepted else "Needs resubmission"
        c.execute("UPDATE lending_documents SET status=?,review_note=? WHERE id=?",(status,note.strip(),doc_id))
        open_docs=c.execute("SELECT 1 FROM lending_documents WHERE application_id=? AND partner_id=? AND status!='Reviewed'",(case_id,a["partner_id"])).fetchone()
        waiting=c.execute("SELECT 1 FROM lending_documents WHERE application_id=? AND partner_id=? AND status IN ('Requested','Needs resubmission')",(case_id,a["partner_id"])).fetchone()
        _status(c,r,a,"Documents requested" if waiting else "Documents submitted" if open_docs else "Under review",f"{d['category']}: {status}. {note.strip()}")

def save_checks(username,case_id,checks):
    a=_actor(username,"Lender")
    if not set(checks)<=set(CHECKS):raise ValueError("Unknown review checkpoint.")
    with db.connect() as c:
        c.execute("BEGIN IMMEDIATE");r=_access(c,a,case_id,("Under review","Documents requested","Documents submitted"))
        c.execute("UPDATE lending_cases SET review_checks=? WHERE application_id=?",(json.dumps(list(checks)),case_id))
        _event(c,r,a,"Review checklist updated",f"{len(set(checks))}/{len(CHECKS)} simulated checkpoints marked.")

def decline(username,case_id,note):
    a=_actor(username,"Lender")
    if not note.strip():raise ValueError("Enter a reason for declining the simulated enquiry.")
    with db.connect() as c:
        c.execute("BEGIN IMMEDIATE");r=_access(c,a,case_id,REVIEW_STATES)
        _status(c,r,a,"Lender declined",note.strip())

def offer_terms(product,amount,rate,days,fee,requested_details):
    amount=_finite(amount);rate=_finite(rate);fee=_finite(fee);days=int(days)
    if product not in PRODUCTS or amount<=0 or not 0<=rate<=50 or not 1<=days<=1080 or fee<0:raise ValueError("Invalid simulated offer terms.")
    draw=amount;interest=0
    if product=="Working capital":
        if days%30 or days<30:raise ValueError("Working capital tenure must be in complete 30-day months.")
        n=days//30;m=rate/1200
        emi=draw/n if not m else draw*m/(1-(1+m)**(-n))
        total=round(emi*n,2);interest=round(total-draw,2);net=draw-fee
    elif product=="Bill discounting":
        interest=round(draw*rate/100*days/365,2);total=draw;net=draw-interest-fee;emi=0
    else:
        if days>90:raise ValueError("Fuel draw duration cannot exceed 90 days.")
        util=_finite(requested_details.get("utilization",70))
        if not 0<util<=100:raise ValueError("Invalid fuel utilization.")
        draw=round(amount*util/100,2);interest=round(draw*rate/100*days/365,2);total=round(draw+interest,2);net=draw-fee;emi=0
    if net<=0:raise ValueError("Charges must be less than the disbursement.")
    return {"draw":round(draw,2),"net_disbursed":round(net,2),"total_due":round(total,2),"interest":round(interest,2),"emi":round(emi,2),"processing_fee":round(fee,2)}

def issue_offer(username,case_id,amount,rate,tenure,fee,note):
    a=_actor(username,"Lender")
    if not note.strip():raise ValueError("Record the simulated offer terms and conditions.")
    with db.connect() as c:
        c.execute("BEGIN IMMEDIATE");r=_access(c,a,case_id,("Under review",))
        if set(json.loads(r["review_checks"]))!=set(CHECKS):raise ValueError("Complete all simulated manual review checkpoints.")
        if c.execute("SELECT 1 FROM lending_documents WHERE application_id=? AND partner_id=? AND status!='Reviewed'",(case_id,a["partner_id"])).fetchone():raise ValueError("Resolve all requested documents before issuing an offer.")
        if not 0<_finite(amount)<=r["amount"]:raise ValueError("Offer cannot exceed the requested amount.")
        if r["product"]=="Bill discounting" and int(tenure)>r["tenure"]:raise ValueError("Invoice-backed offer cannot extend past the recorded invoice tenor.")
        terms=offer_terms(r["product"],amount,rate,tenure,fee,json.loads(r["details"]));terms["note"]=note.strip()
        oid=db.uid("OFF")
        c.execute("INSERT INTO lending_offers VALUES (?,?,?,?,?,?,?,?,?,?,?)",(oid,case_id,a["partner_id"],r["product"],float(amount),float(rate),int(tenure),float(fee),json.dumps(terms),"Offered",db.now()))
        _status(c,r,a,"Offer issued","Indicative offer sent to the transport owner.")
        return oid

def offers(username,case_id):
    a=_actor(username,"OurAdmin","Lender","Transport Owner")
    with db.connect() as c:
        r=_access(c,a,case_id)
        sql="SELECT lo.*,p.name partner FROM lending_offers lo JOIN lender_partners p ON p.id=lo.partner_id WHERE lo.application_id=?"
        params=[case_id]
        if a["role"]=="Lender":sql+=" AND lo.partner_id=?";params.append(a["partner_id"])
        return pd.read_sql_query(sql+" ORDER BY lo.created_at DESC,lo.rowid DESC",c,params=params)

def decide_offer(username,case_id,offer_id,accept,note=""):
    a=_actor(username,"Transport Owner")
    with db.connect() as c:
        c.execute("BEGIN IMMEDIATE");r=_access(c,a,case_id,("Offer issued",))
        offer=c.execute("SELECT * FROM lending_offers WHERE id=? AND application_id=? AND partner_id=? AND status='Offered'",(offer_id,case_id,r["partner_id"])).fetchone()
        if not offer:raise ValueError("Offer is not available.")
        c.execute("UPDATE lending_offers SET status=? WHERE id=?",("Accepted" if accept else "Declined",offer_id))
        _status(c,r,a,"Offer accepted" if accept else "Offer declined",note.strip() or "Owner recorded a simulated decision; no legal contract executed.")

def withdraw(username,case_id):
    a=_actor(username,"Transport Owner")
    with db.connect() as c:
        c.execute("BEGIN IMMEDIATE");r=_access(c,a,case_id,tuple(s for s in STAGES if s not in ("Offer accepted","Disbursed","Closed","Withdrawn")))
        c.execute("UPDATE lending_offers SET status='Withdrawn' WHERE application_id=? AND status='Offered'",(case_id,))
        c.execute("UPDATE lending_cases SET partner_id=NULL,consent_at='',consent_by='',snapshot='{}' WHERE application_id=?",(case_id,))
        _status(c,r,a,"Withdrawn","Owner withdrew the enquiry and revoked future partner access.")

def _month_after(d,n):
    offset=d.month-1+n;y=d.year+offset//12;m=offset%12+1
    return date(y,m,min(d.day,calendar.monthrange(y,m)[1]))

def disburse(username,case_id,note):
    a=_actor(username,"Lender")
    if not note.strip():raise ValueError("Enter the simulated disbursement note.")
    with db.connect() as c:
        c.execute("BEGIN IMMEDIATE");r=_access(c,a,case_id,("Offer accepted",))
        o=c.execute("SELECT * FROM lending_offers WHERE application_id=? AND partner_id=? AND status='Accepted'",(case_id,a["partner_id"])).fetchone()
        if not o:raise ValueError("No accepted offer.")
        terms=json.loads(o["terms"]);loan_id=db.uid("LN");today=date.today()
        c.execute("INSERT INTO lending_loans VALUES (?,?,?,?,?,?,?,?,?,?)",(loan_id,case_id,o["id"],a["partner_id"],terms["draw"],terms["net_disbursed"],terms["total_due"],db.now(),db.uid("SIM-DISB"),"Running"))
        n=o["tenure_days"]//30 if o["product"]=="Working capital" else 1
        paise=int(round(terms["total_due"]*100));base,rem=divmod(paise,n)
        for k in range(1,n+1):
            amt=(base+(1 if k<=rem else 0))/100
            due=_month_after(today,k) if o["product"]=="Working capital" else today+timedelta(days=o["tenure_days"])
            c.execute("INSERT INTO lending_installments VALUES (?,?,?,?,0)",(loan_id,k,str(due),amt))
        _status(c,r,a,"Disbursed","SIMULATION only. "+note.strip())
        return loan_id

def loan_detail(username,case_id):
    a=_actor(username,"OurAdmin","Lender","Transport Owner")
    with db.connect() as c:
        r=_access(c,a,case_id)
        loan=c.execute("SELECT * FROM lending_loans WHERE application_id=?",(case_id,)).fetchone()
        if not loan:return None,pd.DataFrame(),pd.DataFrame()
        loan=dict(loan)
        schedule=pd.read_sql_query("SELECT seq,due_date,amount,paid FROM lending_installments WHERE loan_id=? ORDER BY seq",c,params=(loan["id"],))
        schedule["outstanding"]=(schedule.amount-schedule.paid).round(2)
        schedule["status"]=["Paid" if bal<=.001 else "Overdue" if date.fromisoformat(due)<date.today() else "Partial" if paid>0 else "Upcoming" for due,paid,bal in zip(schedule.due_date,schedule.paid,schedule.outstanding)]
        repayments=pd.read_sql_query("SELECT at,amount,reference,note FROM lending_repayments WHERE loan_id=? ORDER BY at",c,params=(loan["id"],))
        loan["outstanding"]=round(float(schedule.outstanding.sum()),2)
        return loan,schedule,repayments

def financed_portfolio(username):
    a=_actor(username,"OurAdmin","Lender")
    sql="""SELECT ll.application_id id, o.name company, a.product, lp.name partner,
        ll.net_disbursed, ll.total_due, ll.status,
        ROUND(COALESCE(SUM(li.amount-li.paid),0),2) outstanding,
        ROUND(COALESCE(SUM(CASE WHEN li.due_date<? THEN li.amount-li.paid ELSE 0 END),0),2) overdue
        FROM lending_loans ll
        JOIN applications a ON a.id=ll.application_id
        JOIN owners o ON o.id=a.owner_id
        JOIN lender_partners lp ON lp.id=ll.partner_id
        JOIN lending_installments li ON li.loan_id=ll.id"""
    params=[str(date.today())]
    if a["role"]=="Lender":
        with db.connect() as c:_partner(c,a)
        sql+=" WHERE ll.partner_id=?";params.append(a["partner_id"])
    return db.query(sql+" GROUP BY ll.id ORDER BY ll.disbursed_at DESC",tuple(params))

def repay(username,case_id,amount,note):
    a=_actor(username,"Lender");amount=round(_finite(amount),2)
    if amount<=0 or not note.strip():raise ValueError("Enter positive simulated repayment and note.")
    with db.connect() as c:
        c.execute("BEGIN IMMEDIATE");r=_access(c,a,case_id,("Disbursed",))
        loan=c.execute("SELECT * FROM lending_loans WHERE application_id=? AND partner_id=? AND status='Running'",(case_id,a["partner_id"])).fetchone()
        if not loan:raise ValueError("No running simulated facility.")
        rows=list(c.execute("SELECT * FROM lending_installments WHERE loan_id=? ORDER BY seq",(loan["id"],)))
        outstanding=round(sum(x["amount"]-x["paid"] for x in rows),2)
        if amount>outstanding:raise ValueError("Repayment cannot exceed outstanding balance.")
        balance=amount
        for x in rows:
            alloc=min(balance,round(x["amount"]-x["paid"],2))
            if alloc>0:c.execute("UPDATE lending_installments SET paid=? WHERE loan_id=? AND seq=?",(round(x["paid"]+alloc,2),loan["id"],x["seq"]))
            balance=round(balance-alloc,2)
            if balance<=0:break
        ref=db.uid("SIM-REPAY")
        c.execute("INSERT INTO lending_repayments VALUES (?,?,?,?,?,?)",(db.uid("RP"),loan["id"],amount,db.now(),ref,note.strip()))
        _event(c,r,a,"Repayment recorded",f"INR {amount:,.2f} · {ref}")
        if round(outstanding-amount,2)==0:
            c.execute("UPDATE lending_loans SET status='Closed' WHERE id=?",(loan["id"],))
            _status(c,r,a,"Closed","Simulated dues fully repaid.")
        return ref
