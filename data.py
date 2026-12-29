"""SQLite repository and deterministic synthetic fleet dataset."""
from pathlib import Path
from datetime import date, timedelta, datetime
import sqlite3, random, os, json, hashlib, uuid
import pandas as pd
from proofs import validate_documents
from seed_identity import company_identity, masked_bank, merchant_identity, customer_identity, registration

DB = Path(os.getenv("FLEETPAY_DB", Path(__file__).parent / "data" / "fleetpay.db"))
DEFAULT_OWNER = "FO-001"
BASE_CATEGORIES = ["Fuel", "Toll", "Repair", "Tyre", "Allowance", "Parking", "Loading"]
CATEGORIES = BASE_CATEGORIES + ["Unbilled Expenses"]
SOURCES = ["Trip advance", "Wallet spend", "Self Fund"]
METHODS = ["Merchant UPI", "Card top-up", "Driver bank transfer"]
ROUTES = [("Bengaluru", "Delhi", 2150), ("Mumbai", "Pune", 150), ("Chennai", "Hyderabad", 630), ("Bengaluru", "Mumbai", 980), ("Delhi", "Jaipur", 280), ("Kolkata", "Patna", 580), ("Ahmedabad", "Mumbai", 525), ("Hyderabad", "Nagpur", 500), ("Bengaluru", "Chennai", 350)]
TODAY = date.today()

def connect():
    DB.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB, timeout=15)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    return c

def query(sql, params=()):
    with connect() as c: return pd.read_sql_query(sql,c,params=params)

def scalar(sql, params=()):
    with connect() as c: return c.execute(sql,params).fetchone()[0]

def now(): return datetime.now().isoformat(timespec="seconds")
def uid(prefix): return f"{prefix}-{uuid.uuid4().hex[:8].upper()}"
def audit(c, action, item, detail, actor, owner_id=DEFAULT_OWNER):
    c.execute("INSERT INTO audit(id,created_at,actor,action,item,detail,owner_id) VALUES (?,?,?,?,?,?,?)",(uid("AUD"),now(),actor,action,item,detail,owner_id))

def _init_legacy():
    with connect() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS drivers(id TEXT PRIMARY KEY,name TEXT,phone TEXT,bank TEXT,experience INTEGER);
        CREATE TABLE IF NOT EXISTS vehicles(id TEXT PRIMARY KEY,plate TEXT,kind TEXT,mileage REAL,age INTEGER);
        CREATE TABLE IF NOT EXISTS merchants(id TEXT PRIMARY KEY,name TEXT,city TEXT,category TEXT,upi TEXT,verified INTEGER,risk INTEGER);
        CREATE TABLE IF NOT EXISTS trips(id TEXT PRIMARY KEY,vehicle_id TEXT REFERENCES vehicles(id),driver_id TEXT REFERENCES drivers(id),origin TEXT,destination TEXT,km INTEGER,start_date TEXT,status TEXT,budget REAL);
        CREATE TABLE IF NOT EXISTS expenses(id TEXT PRIMARY KEY,trip_id TEXT REFERENCES trips(id),merchant_id TEXT REFERENCES merchants(id),category TEXT,amount REAL,expense_date TEXT,source TEXT,reference TEXT,invoice TEXT,document_hash TEXT);
        CREATE TABLE IF NOT EXISTS requests(id TEXT PRIMARY KEY,trip_id TEXT REFERENCES trips(id),merchant_id TEXT REFERENCES merchants(id),category TEXT,amount REAL,reason TEXT,created_at TEXT,invoice TEXT,document_hash TEXT,extracted TEXT,risk REAL,findings TEXT,status TEXT,approved_amount REAL DEFAULT 0,method TEXT DEFAULT '',review_note TEXT DEFAULT '');
        CREATE TABLE IF NOT EXISTS evidence(request_id TEXT PRIMARY KEY REFERENCES requests(id), receipt BLOB, qr BLOB);
        CREATE TABLE IF NOT EXISTS payments(id TEXT PRIMARY KEY,request_id TEXT UNIQUE REFERENCES requests(id),trip_id TEXT REFERENCES trips(id),amount REAL,method TEXT,status TEXT,created_at TEXT,reference TEXT);
        CREATE TABLE IF NOT EXISTS audit(id TEXT PRIMARY KEY,created_at TEXT,actor TEXT,action TEXT,item TEXT,detail TEXT);
        CREATE TABLE IF NOT EXISTS receivables(id TEXT PRIMARY KEY,customer TEXT,amount REAL,days INTEGER,status TEXT);
        CREATE TABLE IF NOT EXISTS applications(id TEXT PRIMARY KEY,product TEXT,amount REAL,tenure INTEGER,created_at TEXT,status TEXT,details TEXT);
        CREATE INDEX IF NOT EXISTS expense_trip ON expenses(trip_id);
        CREATE INDEX IF NOT EXISTS request_trip ON requests(trip_id);
        """)
        c.execute("BEGIN IMMEDIATE")
        if c.execute("SELECT COUNT(*) FROM vehicles").fetchone()[0]: return
        r=random.Random(42)
        first=["Ramesh","Suresh","Manoj","Rajesh","Vijay","Prakash","Anil","Deepak","Sunil","Arun","Mahesh","Sanjay","Gopal","Naveen","Kiran"]
        last=["Kumar","Yadav","Singh","Sharma","Reddy","Patel","Das","Verma"]
        drivers=[(f"D{i+1:03}",f"{first[i%15]} {last[(i//15)%8]}",f"•••• {1000+i}",masked_bank(1,i),r.randint(2,22)) for i in range(120)]
        c.executemany("INSERT INTO drivers VALUES (?,?,?,?,?)",drivers)
        vehicles=[(f"V{i+1:03}",f"KA {1+i%9:02} FP {1001+i}",r.choice(["Heavy truck","Medium truck","Trailer"]),round(r.uniform(3.2,6.8),1),r.randint(1,12)) for i in range(100)]
        c.executemany("INSERT INTO vehicles VALUES (?,?,?,?,?)",vehicles)
        cities=["Nagpur","Bengaluru","Mumbai","Pune","Delhi","Hyderabad","Chennai","Jaipur","Kolkata","Ahmedabad"]
        merchants=[(f"M{i+1:03}",merchant_identity(1,i,cities[i%10],["Repair","Fuel","Tyre","Loading","Parking"][i//10])[0],cities[i%10],["Repair","Fuel","Tyre","Loading","Parking"][i//10],merchant_identity(1,i,cities[i%10],["Repair","Fuel","Tyre","Loading","Parking"][i//10])[1],int(i%7!=0),r.randint(5,25) if i%7 else r.randint(45,85)) for i in range(50)]
        c.executemany("INSERT INTO merchants VALUES (?,?,?,?,?,?,?)",merchants)
        trips=[]
        for i in range(300):
            orig,dest,km=ROUTES[i%len(ROUTES)]
            v=vehicles[i%100]
            d=drivers[i%120]
            active=i>=220
            if active: d=drivers[i-220]; v=vehicles[i-220]
            start=TODAY-timedelta(days=r.randint(0,8) if active else r.randint(15,185))
            budget=round((km/v[3]*95+km*3.8+2200)*r.uniform(1.04,1.22)/100)*100
            trips.append((f"TRP-{i+1:04}",v[0],d[0],orig,dest,km,str(start),"Active" if active else "Completed",budget))
        c.executemany("INSERT INTO trips VALUES (?,?,?,?,?,?,?,?,?)",trips)
        exps=[]
        for i,t in enumerate(trips):
            n=17 if i<200 else 16
            total=t[-1]*r.uniform(.48,.91 if t[-2]=="Active" else 1.12)
            weights=[r.uniform(.2,2.5) for _ in range(n)]
            for j,w in enumerate(weights):
                cat=r.choices(BASE_CATEGORIES,[52,15,8,5,10,5,5])[0]
                amt=round(total*w/sum(weights),2)
                m=r.choice([m for m in merchants if m[3]==cat] or merchants)
                eid=f"E{i:03}{j:02}"
                exps.append((eid,t[0],m[0],cat,amt,str(min(TODAY,date.fromisoformat(t[6])+timedelta(days=r.randint(0,5)))),"Trip advance",f"SIM-{eid}",f"INV-{eid}",""))
        c.executemany("INSERT INTO expenses VALUES (?,?,?,?,?,?,?,?,?,?)",exps)
        # 200 demo requests: 18 live approvals, remainder historic.
        for i in range(200):
            pending=i<18
            t=trips[220+i%80] if pending else trips[(i-18)%220]
            m=merchants[i%50]
            cat=["Repair","Tyre","Fuel"][i%3]
            amount=[8500,12000,6500,3500,18000,2200][i%6]+(i//6)*100
            risk=[14,42,78,18,65,31][i%6]
            status="Pending" if pending else ("Rejected" if i%4==0 else "Approved")
            rid=f"ER-{1001+i}"
            created=str(TODAY-timedelta(days=0 if pending else r.randint(10,160)))+"T10:30:00"
            findings=[{"check":"Historical risk assessment","severity":"Low" if risk<25 else "Review" if risk<60 else "High","detail":"Preloaded risk score; not externally verified","points":risk}]
            method=METHODS[i%3] if status=="Approved" else ""
            approved=amount if status=="Approved" else 0
            c.execute("INSERT INTO requests VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",(rid,t[0],m[0],cat,amount,f"Unexpected {cat.lower()} required during transit",created,f"INV-{rid}","",json.dumps({"merchant":m[1],"amount":amount,"invoice":f"INV-{rid}","source":"Preloaded history","vehicle":""}),risk,json.dumps(findings),status,approved,method,"Historical decision" if not pending else ""))
            if approved:
                c.execute("INSERT INTO payments VALUES (?,?,?,?,?,?,?,?)",(uid("PAY"),rid,t[0],approved,method,"Simulated settled",created,"SIM-"+rid))
                if method=="Merchant UPI":
                    c.execute("INSERT INTO expenses VALUES (?,?,?,?,?,?,?,?,?,?)",(uid("EXP"),t[0],m[0],cat,approved,created[:10],method,"SIM-"+rid,f"INV-{rid}",""))
                else: # historic topups spent and booked separately
                    c.execute("INSERT INTO expenses VALUES (?,?,?,?,?,?,?,?,?,?)",(uid("EXP"),t[0],m[0],cat,approved,created[:10],"Wallet spend","SIM-"+rid,f"INV-{rid}",""))
        c.executemany("INSERT INTO receivables VALUES (?,?,?,?,?)",[(f"FR-{100+i}",customer_identity(1,i),a,d,"Unpaid") for i,(a,d) in enumerate([(820000,45),(540000,60),(310000,30),(680000,75),(255000,25),(410000,35)])])
        c.execute("INSERT INTO audit(id,created_at,actor,action,item,detail) VALUES (?,?,?,?,?,?)",(uid("AUD"),now(),"System","Workspace initialized","SYSTEM","Synthetic fleet records generated"))


def init():
    _init_legacy()
    with connect() as c:
        c.execute("BEGIN IMMEDIATE")
        c.execute("CREATE TABLE IF NOT EXISTS owners(id TEXT PRIMARY KEY,name TEXT NOT NULL,city TEXT NOT NULL)")
        cols={r["name"] for r in c.execute("PRAGMA table_info(owners)")}
        for field in ("owner_name","finance_name"):
            if field not in cols:c.execute(f"ALTER TABLE owners ADD COLUMN {field} TEXT NOT NULL DEFAULT ''")
        label,owner_name,finance_name=company_identity(1)
        c.execute("INSERT OR IGNORE INTO owners(id,name,city,owner_name,finance_name) VALUES (?,?,?,?,?)",(DEFAULT_OWNER,label,"Bengaluru",owner_name,finance_name))
        for table in ("drivers","vehicles","merchants","trips","audit","receivables","applications"):
            cols={r["name"] for r in c.execute(f"PRAGMA table_info({table})")}
            if "owner_id" not in cols:
                c.execute(f"ALTER TABLE {table} ADD COLUMN owner_id TEXT NOT NULL DEFAULT 'FO-001'")
            c.execute(f"CREATE INDEX IF NOT EXISTS idx_{table}_owner ON {table}(owner_id)")
        c.execute("CREATE INDEX IF NOT EXISTS idx_payment_trip ON payments(trip_id)")
        c.execute("""CREATE TABLE IF NOT EXISTS documents(id TEXT PRIMARY KEY,owner_id TEXT NOT NULL REFERENCES owners(id),
            kind TEXT NOT NULL,entity_id TEXT NOT NULL,name TEXT NOT NULL,mime TEXT NOT NULL,size INTEGER NOT NULL,
            sha256 TEXT NOT NULL,content BLOB NOT NULL,created_at TEXT NOT NULL)""")
        c.execute("CREATE INDEX IF NOT EXISTS idx_doc_entity ON documents(owner_id,kind,entity_id)")
        c.execute("""CREATE TABLE IF NOT EXISTS reimbursements(expense_id TEXT PRIMARY KEY REFERENCES expenses(id),
            status TEXT NOT NULL,amount REAL NOT NULL,reference TEXT NOT NULL DEFAULT '',review_note TEXT NOT NULL DEFAULT '',
            reviewed_at TEXT NOT NULL DEFAULT '')""")
        c.execute("""CREATE TABLE IF NOT EXISTS expense_notes(expense_id TEXT PRIMARY KEY REFERENCES expenses(id),note TEXT NOT NULL)""")
        # "NA" is a real directory placeholder, scoped per organization, never a payable beneficiary.
        c.execute("INSERT OR IGNORE INTO merchants(id,name,city,category,upi,verified,risk,owner_id) VALUES (?,?,?,?,?,?,?,?)",
                  ("FO-001-NA","NA","NA","NA","",0,0,DEFAULT_OWNER))
        existing={x[0] for x in c.execute("SELECT id FROM owners")}
        for i in range(2,101):
            owner=f"FO-{i:03}"
            if owner not in existing:_seed_owner(c,i,owner)
        _refresh_seed_identities(c)

def _refresh_seed_identities(c):
    """Upgrade only recognized generated identity fields, not amounts, IDs or user proof.

    Old invoice images and manually entered request evidence remain immutable.
    Existing vehicle registrations are intentionally retained because they may
    have been referenced in documents and other records.
    """
    c.execute("CREATE TABLE IF NOT EXISTS app_metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL)")
    if c.execute("SELECT 1 FROM app_metadata WHERE key='natural_seed_identities_v2'").fetchone():return
    accounts_exists=bool(c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='accounts'").fetchone())
    for row in list(c.execute("SELECT id,name,city,owner_name,finance_name FROM owners")):
        owner=row["id"]
        if not owner.startswith("FO-") or not owner[3:].isdigit():continue
        i=int(owner[3:]);prefix=f"O{i:03}"
        label,contact,finance=company_identity(i)
        old_label=f"Fleet {i:03} · {row['city']} {'Transport' if i==1 else 'Logistics'} (Demo)"
        display=row["name"]
        if i<=100:
            if display==old_label:display=label
            contact=row["owner_name"] or contact
            finance=row["finance_name"] or finance
        else:
            # Earlier signup appended exactly this suffix. Preserve the chosen
            # business name and actual account owner's display name.
            if display.endswith(" (Demo)"):display=display[:-7]
            contact=row["owner_name"]
            finance=row["finance_name"]
            if not contact and accounts_exists:
                a=c.execute("SELECT display_name FROM accounts WHERE owner_id=? AND role='Transport Owner' ORDER BY created_at LIMIT 1",(owner,)).fetchone()
                if a:contact=a[0]
        c.execute("UPDATE owners SET name=?,owner_name=?,finance_name=? WHERE id=?",(display,contact,finance,owner))
        for d in list(c.execute("SELECT id,bank FROM drivers WHERE owner_id=? AND bank LIKE 'Demo A/c ••%'",(owner,))):
            try:j=int(d["id"].rsplit("D",1)[-1])-1
            except ValueError:continue
            if j>=0 and d["bank"]==f"Demo A/c ••{3000+j}":
                c.execute("UPDATE drivers SET bank=? WHERE id=?",(masked_bank(i,j),d["id"]))
        for m in list(c.execute("SELECT id,name,city,category,upi FROM merchants WHERE owner_id=? AND category!='NA'",(owner,))):
            try:j=int(m["id"].rsplit("M",1)[-1])-1
            except ValueError:continue
            categories=("Repair","Fuel","Tyre","Loading","Parking") if i==1 else ("Repair","Fuel","Tyre")
            old_suffix=("Auto Care","Highway Fuel","Fleet Tyres","Roadside Services","Transit Plaza")
            if j<0 or j//10>=len(categories) or m["category"]!=categories[j//10]:continue
            old_name=f"{m['city']} {old_suffix[j//10]}"+("" if i==1 else " (Demo)")
            old_upi=f"merchant{j+1:02}@demo" if i==1 else f"{prefix.lower()}merchant{j+1:02}@demo"
            new_name,new_upi=merchant_identity(i,j,m["city"],m["category"])
            c.execute("UPDATE merchants SET name=?,upi=? WHERE id=?",
                      (new_name if m["name"]==old_name else m["name"],new_upi if m["upi"]==old_upi else m["upi"],m["id"]))
        for j in range(6):
            rid=f"FR-{100+j}" if i==1 else f"{prefix}-FR{j+1:02}"
            old_customer=("Apex Retail","Zenith Manufacturing","BlueLine Distribution","Orion Foods","Metro Industrial","Summit Logistics")[j] if i==1 else f"Demo Freight Customer {j+1}"
            c.execute("UPDATE receivables SET customer=? WHERE owner_id=? AND id=? AND customer=?",(customer_identity(i,j),owner,rid,old_customer))
        expense_id=f"{prefix}-SELF001"
        c.execute("UPDATE expense_notes SET note=? WHERE expense_id=? AND note=?",("Roadside incidental expense; no bill supplied.",expense_id,"Demo roadside incidental expense; no bill supplied."))
        c.execute("UPDATE documents SET name=? WHERE owner_id=? AND entity_id=? AND kind='expense' AND name=?",("roadside-expense-note.txt",owner,expense_id,"demo-proof.txt"))
    # Re-label the original generated risk assessments, never submitted or
    # uploaded evidence. The seeded records have empty evidence hashes.
    for r in list(c.execute("""SELECT q.id,q.document_hash,q.extracted,q.findings,q.review_note,m.name merchant
        FROM requests q JOIN merchants m ON m.id=q.merchant_id
        WHERE q.document_hash='' AND q.extracted LIKE '%Synthetic sample%' AND q.findings LIKE '%Historical sample%'""")):
        try:
            extracted=json.loads(r["extracted"]);findings=json.loads(r["findings"])
        except (TypeError,ValueError):continue
        if extracted.get("source")!="Synthetic sample" or not isinstance(findings,list) or len(findings)!=1 or findings[0].get("check")!="Historical sample":continue
        extracted.update(source="Preloaded history",merchant=r["merchant"])
        findings[0].update(check="Historical risk assessment",detail="Preloaded risk score; not externally verified")
        note="Historical decision" if r["review_note"]=="Synthetic history" else r["review_note"]
        c.execute("UPDATE requests SET extracted=?,findings=?,review_note=? WHERE id=?",(json.dumps(extracted),json.dumps(findings),note,r["id"]))
    c.execute("UPDATE applications SET status='Enquiry recorded' WHERE status='Demo submitted'")
    c.execute("UPDATE audit SET action='Workspace initialized' WHERE actor='System' AND action='Demo initialized' AND item='SYSTEM'")
    c.execute("INSERT INTO app_metadata(key,value) VALUES ('natural_seed_identities_v2','1')")


def _seed_owner(c,i,owner,vehicle_count=None,company_name=None,company_city=None,contact_name=None):
    r=random.Random(1042+i)
    cities=["Bengaluru","Mumbai","Delhi","Chennai","Hyderabad","Pune","Kolkata","Ahmedabad","Jaipur","Nagpur"]
    city=company_city or cities[(i-1)%len(cities)]
    label,owner_name,finance_name=company_identity(i)
    label=company_name or label
    if contact_name:
        owner_name=contact_name
        finance_name=""
    c.execute("INSERT INTO owners(id,name,city,owner_name,finance_name) VALUES (?,?,?,?,?)",(owner,label,city,owner_name,finance_name))
    # Deliberately include 20-vehicle small fleets and 120–150 vehicle large fleets.
    n=vehicle_count if vehicle_count is not None else 20 if i==2 else 150 if i==100 else r.randint(20,150)
    active_n=max(1,int(n*.72));prefix=f"O{i:03}"
    first=["Ramesh","Suresh","Manoj","Rajesh","Vijay","Prakash","Anil","Deepak","Sunil","Arun","Mahesh","Sanjay","Gopal","Naveen","Kiran"]
    last=["Kumar","Yadav","Singh","Sharma","Reddy","Patel","Das","Verma"]
    d=[(f"{prefix}-D{j+1:03}",f"{first[j%15]} {last[(j//15+i)%8]}",f"•••• {1000+j}",masked_bank(i,j),r.randint(2,22),owner) for j in range(n+max(4,n//5))]
    v=[(f"{prefix}-V{j+1:03}",registration(i,j,city),r.choice(["Heavy truck","Medium truck","Trailer"]),round(r.uniform(3.2,6.8),1),r.randint(1,12),owner) for j in range(n)]
    m=[(f"{prefix}-M{j+1:02}",merchant_identity(i,j,cities[j%10],["Repair","Fuel","Tyre"][j//10])[0],cities[j%10],["Repair","Fuel","Tyre"][j//10],merchant_identity(i,j,cities[j%10],["Repair","Fuel","Tyre"][j//10])[1],int(j%7!=0),r.randint(5,25) if j%7 else r.randint(45,85),owner) for j in range(30)]
    na=(f"{owner}-NA","NA","NA","NA","",0,0,owner)
    c.executemany("INSERT INTO drivers(id,name,phone,bank,experience,owner_id) VALUES (?,?,?,?,?,?)",d)
    c.executemany("INSERT INTO vehicles(id,plate,kind,mileage,age,owner_id) VALUES (?,?,?,?,?,?)",v)
    c.executemany("INSERT INTO merchants(id,name,city,category,upi,verified,risk,owner_id) VALUES (?,?,?,?,?,?,?,?)",m+[na])
    tt=[];ee=[];rr=[];pp=[]
    completed_n=2*n
    for j in range(completed_n+active_n):
        active=j>=completed_n; k=j-completed_n if active else j
        vv=v[k%n];dd=d[k%len(d)]
        orig,dest,km=ROUTES[(j+i)%len(ROUTES)]
        start=TODAY-timedelta(days=r.randint(0,8) if active else r.randint(15,185))
        budget=round((km/vv[3]*95+km*3.8+2200)*r.uniform(1.04,1.22)/100)*100
        tid=f"{prefix}-TRP{j+1:04}"
        tt.append((tid,vv[0],dd[0],orig,dest,km,str(start),"Active" if active else "Completed",budget,owner))
        count=r.randint(6,10);weights=[r.uniform(.2,2.5) for _ in range(count)];total=budget*r.uniform(.48,.90 if active else 1.12)
        for k,w in enumerate(weights):
            cat=r.choices(BASE_CATEGORIES,[52,15,8,5,10,5,5])[0]
            mm=r.choice([a for a in m if a[3]==cat] or m)
            eid=f"{prefix}-E{j+1:04}-{k+1:02}"
            ee.append((eid,tid,mm[0],cat,round(total*w/sum(weights),2),str(min(TODAY,start+timedelta(days=r.randint(0,5)))),"Trip advance",f"SIM-{eid}",f"INV-{eid}",""))
    # Every organization has current emergency examples and historical decisions.
    for j in range(max(10,n)):
        live=j<min(active_n,max(3,n//6))
        t=tt[completed_n+j%active_n] if live else tt[j%completed_n]
        mm=m[j%30];cat=mm[3];amount=float([3500,6500,8500,12000,2200][j%5]);risk=[14,42,78,18,65,31][j%6]
        status="Pending" if live else "Rejected" if j%4==0 else "Approved"
        rid=f"{prefix}-ER{j+1:04}";created=str(TODAY-timedelta(days=0 if live else r.randint(10,160)))+"T10:30:00"
        method=METHODS[j%3] if status=="Approved" else "";approved=amount if status=="Approved" else 0
        findings=[{"check":"Historical risk assessment","severity":"Low" if risk<25 else "Review" if risk<60 else "High","detail":"Preloaded risk score; not externally verified","points":risk}]
        rr.append((rid,t[0],mm[0],cat,amount,f"Unexpected {cat.lower()} during transit",created,f"INV-{rid}","",json.dumps({"source":"Preloaded history","merchant":mm[1],"amount":amount}),risk,json.dumps(findings),status,approved,method,"Historical decision" if not live else ""))
        if approved:
            pp.append((f"{prefix}-PAY{j+1:04}",rid,t[0],approved,method,"Simulated settled",created,f"SIM-{rid}"))
            ee.append((f"{prefix}-X{j+1:04}",t[0],mm[0],cat,approved,created[:10],method if method=="Merchant UPI" else "Wallet spend",f"SIM-{rid}",f"INV-{rid}",""))
    c.executemany("INSERT INTO trips(id,vehicle_id,driver_id,origin,destination,km,start_date,status,budget,owner_id) VALUES (?,?,?,?,?,?,?,?,?,?)",tt)
    c.executemany("INSERT INTO expenses VALUES (?,?,?,?,?,?,?,?,?,?)",ee)
    c.executemany("INSERT INTO requests VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",rr)
    c.executemany("INSERT INTO payments VALUES (?,?,?,?,?,?,?,?)",pp)
    # A synthetic unbilled self-funded example, with a labelled text proof, to illustrate reimbursement.
    expense_id=f"{prefix}-SELF001"
    c.execute("INSERT INTO expenses VALUES (?,?,?,?,?,?,?,?,?,?)",(expense_id,tt[-1][0],na[0],"Unbilled Expenses",450,str(TODAY),"Self Fund",f"SIM-{expense_id}","",""))
    c.execute("INSERT INTO reimbursements(expense_id,status,amount) VALUES (?,?,?)",(expense_id,"Pending",450))
    c.execute("INSERT INTO expense_notes VALUES (?,?)",(expense_id,"Roadside incidental expense; no bill supplied."))
    _store_documents(c,owner,"expense",expense_id,validate_documents([("roadside-expense-note.txt",b"Illustrative record: driver paid INR 450 for an unbilled roadside expense.")]))
    c.executemany("INSERT INTO receivables(id,customer,amount,days,status,owner_id) VALUES (?,?,?,?,?,?)",[(f"{prefix}-FR{j+1:02}",customer_identity(i,j),r.randint(50,800)*1000,r.choice([25,30,45,60,75]),"Unpaid",owner) for j in range(6)])
    audit(c,"Workspace initialized","SYSTEM",f"Seeded {n} vehicles and {len(tt)} trips","System",owner)

def owners_df():
    return query("""SELECT o.id,o.name,o.city,o.owner_name,o.finance_name,COUNT(v.id) vehicle_count FROM owners o LEFT JOIN vehicles v ON v.owner_id=o.id GROUP BY o.id,o.name,o.city ORDER BY o.id""")

def trips_df(owner_id=DEFAULT_OWNER):
    return query("""WITH owned AS (SELECT * FROM trips WHERE owner_id=?)
    SELECT t.*,d.name driver,v.plate,v.kind,v.mileage,
    COALESCE(e.spent,0) spent,COALESCE(e.wallet_spent,0) wallet_spent,COALESCE(e.self_funded,0) self_funded,
    COALESCE(e.pending_reimbursement,0) pending_reimbursement,COALESCE(e.reimbursed,0) reimbursed,
    COALESCE(p.funding,0) emergency_funding,
    t.budget+COALESCE(p.funding,0)-COALESCE(e.wallet_spent,0) balance
    FROM owned t JOIN drivers d ON d.id=t.driver_id JOIN vehicles v ON v.id=t.vehicle_id
    LEFT JOIN (SELECT x.trip_id,SUM(x.amount) spent,
        SUM(CASE WHEN x.source!='Self Fund' THEN x.amount ELSE 0 END) wallet_spent,
        SUM(CASE WHEN x.source='Self Fund' THEN x.amount ELSE 0 END) self_funded,
        SUM(CASE WHEN rb.status IN ('Pending','Held') THEN rb.amount ELSE 0 END) pending_reimbursement,
        SUM(CASE WHEN rb.status='Approved' THEN rb.amount ELSE 0 END) reimbursed
        FROM expenses x JOIN owned t ON t.id=x.trip_id LEFT JOIN reimbursements rb ON rb.expense_id=x.id GROUP BY x.trip_id)e ON e.trip_id=t.id
    LEFT JOIN (SELECT x.trip_id,SUM(x.amount) funding FROM payments x JOIN owned t ON t.id=x.trip_id WHERE x.status='Simulated settled' GROUP BY x.trip_id)p ON p.trip_id=t.id
    ORDER BY t.start_date DESC,t.id""",(owner_id,))

def requests_df(owner_id=DEFAULT_OWNER):
    return query("""SELECT r.*,t.origin,t.destination,t.status trip_status,t.driver_id,d.name driver,v.plate,m.name merchant,m.upi,m.city,m.verified
    FROM requests r JOIN trips t ON t.id=r.trip_id JOIN drivers d ON d.id=t.driver_id JOIN vehicles v ON v.id=t.vehicle_id JOIN merchants m ON m.id=r.merchant_id WHERE t.owner_id=? ORDER BY r.created_at DESC""",(owner_id,))

def expense_df(owner_id=DEFAULT_OWNER):
    return query("""SELECT e.*,t.driver_id,d.name driver,v.plate,t.origin||' → '||t.destination route,m.name merchant,
    COALESCE(n.note,'') note,COALESCE(rb.status,'Not applicable') reimbursement_status,
    COALESCE((SELECT COUNT(*) FROM documents doc WHERE doc.owner_id=t.owner_id AND doc.kind='expense' AND doc.entity_id=e.id),0) proof_count
    FROM expenses e JOIN trips t ON t.id=e.trip_id JOIN drivers d ON d.id=t.driver_id JOIN vehicles v ON v.id=t.vehicle_id LEFT JOIN merchants m ON m.id=e.merchant_id LEFT JOIN reimbursements rb ON rb.expense_id=e.id LEFT JOIN expense_notes n ON n.expense_id=e.id WHERE t.owner_id=? ORDER BY expense_date DESC,e.id""",(owner_id,))

def payment_df(owner_id=DEFAULT_OWNER):
    return query("""SELECT p.*,d.name driver,v.plate FROM payments p JOIN trips t ON t.id=p.trip_id
    JOIN drivers d ON d.id=t.driver_id JOIN vehicles v ON v.id=t.vehicle_id WHERE t.owner_id=? ORDER BY p.created_at DESC""",(owner_id,))

def reimbursement_df(owner_id=DEFAULT_OWNER):
    return query("""SELECT rb.*,e.trip_id,e.category,e.expense_date,t.driver_id,d.name driver,v.plate,m.name merchant,COALESCE(n.note,'') note
    FROM reimbursements rb JOIN expenses e ON e.id=rb.expense_id JOIN trips t ON t.id=e.trip_id
    JOIN drivers d ON d.id=t.driver_id JOIN vehicles v ON v.id=t.vehicle_id LEFT JOIN merchants m ON m.id=e.merchant_id
    LEFT JOIN expense_notes n ON n.expense_id=e.id WHERE t.owner_id=? ORDER BY e.expense_date DESC,e.id""",(owner_id,))

def _store_documents(c,owner_id,kind,entity_id,docs):
    c.executemany("INSERT INTO documents VALUES (?,?,?,?,?,?,?,?,?,?)",[(uid("DOC"),owner_id,kind,entity_id,name,mime,size,sha,raw,now()) for name,mime,size,sha,raw in docs])

def list_documents(kind,entity_id,owner_id=DEFAULT_OWNER,driver_id=None):
    if kind not in ("expense","request"):raise ValueError("Unsupported evidence type.")
    source="expenses" if kind=="expense" else "requests"
    return query(f"""SELECT x.id,x.name,x.mime,x.size,x.content,x.created_at FROM documents x JOIN {source} item ON item.id=x.entity_id
        JOIN trips t ON t.id=item.trip_id WHERE x.owner_id=? AND t.owner_id=? AND x.kind=? AND x.entity_id=? AND (? IS NULL OR t.driver_id=?) ORDER BY x.created_at,x.name""",
        (owner_id,owner_id,kind,entity_id,driver_id,driver_id))

def _trip(c,trip,owner_id,driver_id=None,active_required=True):
    t=c.execute("SELECT * FROM trips WHERE id=? AND owner_id=? AND (? IS NULL OR driver_id=?)",(trip,owner_id,driver_id,driver_id)).fetchone()
    if not t or (active_required and t["status"]!="Active"):raise ValueError("Choose an active trip assigned to this organization.")
    return t

def _merchant(c,merchant,owner_id,category):
    m=c.execute("SELECT * FROM merchants WHERE id=? AND owner_id=?",(merchant,owner_id)).fetchone()
    if not m:raise ValueError("Select a merchant in the current organization.")
    if category not in CATEGORIES:raise ValueError("Invalid expense category.")
    if category=="Unbilled Expenses" and m["category"]!="NA":raise ValueError("Unbilled expenses require merchant NA.")
    return m

def _duplicate_invoice(c,owner_id,merchant,invoice):
    return bool(invoice and c.execute("SELECT 1 FROM expenses e JOIN trips t ON t.id=e.trip_id WHERE t.owner_id=? AND e.merchant_id=? AND e.invoice=?",(owner_id,merchant,invoice)).fetchone())

def submit_request(trip,merchant,category,amount,reason,invoice,doc_hash,extracted,risk,findings,receipt=None,qr=None,*,owner_id=DEFAULT_OWNER,driver_id=None,documents=None):
    if amount<=0 or not reason.strip(): raise ValueError("A positive amount and reason are required.")
    docs=validate_documents(documents)
    if category=="Unbilled Expenses" and not (docs or receipt):raise ValueError("Attach supporting proof for unbilled expenses.")
    rid=uid("ER")
    with connect() as c:
        c.execute("BEGIN IMMEDIATE")
        t=_trip(c,trip,owner_id,driver_id)
        _merchant(c,merchant,owner_id,category)
        c.execute("INSERT INTO requests VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",(rid,trip,merchant,category,amount,reason,now(),invoice,doc_hash,json.dumps(extracted),risk,json.dumps(findings),"Pending",0,"",""))
        if receipt or qr: c.execute("INSERT INTO evidence VALUES (?,?,?)",(rid,receipt,qr))
        _store_documents(c,owner_id,"request",rid,docs)
        audit(c,"Request submitted",rid,f"{category}: INR {amount:,.2f}",t["driver_id"],owner_id)
    return rid

def decide(rid, action, amount=0, method="", note="", actor="Transport Owner", *,owner_id=DEFAULT_OWNER):
    if action not in ("Approved","Rejected","Held"): raise ValueError("Invalid decision.")
    with connect() as c:
        c.execute("BEGIN IMMEDIATE")
        r=c.execute("SELECT r.* FROM requests r JOIN trips t ON t.id=r.trip_id WHERE r.id=? AND t.owner_id=?",(rid,owner_id)).fetchone()
        if not r or r["status"] not in ("Pending","Held"): raise ValueError("Request not available or already finalized.")
        if action=="Approved":
            if not 0<amount<=r["amount"]: raise ValueError("Approval amount must be within requested amount.")
            if method not in METHODS: raise ValueError("Select a payment method.")
            if method=="Merchant UPI" and c.execute("SELECT category FROM merchants WHERE id=?",(r["merchant_id"],)).fetchone()[0]=="NA":raise ValueError("Merchant NA cannot receive a UPI payment. Use a driver transfer or card top-up.")
            if r["risk"]>=60 and not note.strip(): raise ValueError("High-risk override requires a review note.")
            if any(f.get("check")=="Duplicate evidence" and f.get("points",0)>0 for f in json.loads(r["findings"])): raise ValueError("Duplicate evidence must not be paid.")
            if _duplicate_invoice(c,owner_id,r["merchant_id"],r["invoice"]):raise ValueError("Invoice already paid or recorded.")
            if r["document_hash"] and c.execute("SELECT 1 FROM requests q JOIN trips t ON t.id=q.trip_id WHERE t.owner_id=? AND q.id!=? AND q.document_hash=? AND q.status='Approved'",(owner_id,rid,r["document_hash"])).fetchone():raise ValueError("Document already funded.")
            if r["invoice"] and c.execute("SELECT 1 FROM requests q JOIN trips t ON t.id=q.trip_id WHERE t.owner_id=? AND q.id!=? AND q.merchant_id=? AND q.invoice=? AND q.status='Approved'",(owner_id,rid,r["merchant_id"],r["invoice"])).fetchone():raise ValueError("Invoice already funded.")
            ref="SIM-"+uid("TX")
            c.execute("INSERT INTO payments VALUES (?,?,?,?,?,?,?,?)",(uid("PAY"),rid,r["trip_id"],amount,method,"Simulated settled",now(),ref))
            if method=="Merchant UPI":
                c.execute("INSERT INTO expenses VALUES (?,?,?,?,?,?,?,?,?,?)",(uid("EXP"),r["trip_id"],r["merchant_id"],r["category"],amount,str(TODAY),method,ref,r["invoice"],r["document_hash"]))
        else: amount=0; method=""
        c.execute("UPDATE requests SET status=?,approved_amount=?,method=?,review_note=? WHERE id=?",(action,amount,method,note,rid))
        audit(c,action,rid,f"INR {amount:,.2f}; {method}; {note}",actor,owner_id)

def log_expense(trip,merchant,category,amount,invoice,source="Trip advance",*,owner_id=DEFAULT_OWNER,driver_id=None,documents=None,note=""):
    if amount<=0:raise ValueError("Enter positive expense.")
    if source not in SOURCES:raise ValueError("Select a supported funding source.")
    docs=validate_documents(documents)
    if (category=="Unbilled Expenses" or source=="Self Fund") and not docs:raise ValueError("Attach proof for unbilled or self-funded expenses.")
    if (category=="Unbilled Expenses" or source=="Self Fund") and not note.strip():raise ValueError("Describe the unbilled or self-funded expense.")
    with connect() as c:
        c.execute("BEGIN IMMEDIATE")
        t=_trip(c,trip,owner_id,driver_id)
        _merchant(c,merchant,owner_id,category)
        spent=c.execute("SELECT COALESCE(SUM(amount),0) FROM expenses WHERE trip_id=? AND source!='Self Fund'",(trip,)).fetchone()[0]
        funding=c.execute("SELECT COALESCE(SUM(amount),0) FROM payments WHERE trip_id=? AND status='Simulated settled'",(trip,)).fetchone()[0]
        if source!="Self Fund" and amount>t["budget"]+funding-spent+0.005:raise ValueError("Insufficient trip balance. Raise emergency funding request or record a genuine self-funded expense.")
        if _duplicate_invoice(c,owner_id,merchant,invoice):raise ValueError("Invoice already booked for this merchant.")
        for _,_,_,sha,_ in docs:
            if c.execute("SELECT 1 FROM documents WHERE owner_id=? AND kind='expense' AND sha256=?",(owner_id,sha)).fetchone():raise ValueError("The same proof is already attached to a recorded expense.")
        eid=uid("EXP")
        c.execute("INSERT INTO expenses VALUES (?,?,?,?,?,?,?,?,?,?)",(eid,trip,merchant,category,amount,str(TODAY),source,"SIM-"+eid,invoice,docs[0][3] if docs else ""))
        if note.strip():c.execute("INSERT INTO expense_notes VALUES (?,?)",(eid,note.strip()))
        _store_documents(c,owner_id,"expense",eid,docs)
        if source=="Self Fund":c.execute("INSERT INTO reimbursements(expense_id,status,amount) VALUES (?,?,?)",(eid,"Pending",amount))
        audit(c,"Expense recorded",eid,f"{trip}: INR {amount:,.2f}; {source}",t["driver_id"],owner_id)
        return eid

def decide_reimbursement(expense_id,action,note="",actor="Transport Owner",*,owner_id=DEFAULT_OWNER):
    if action not in ("Approved","Rejected","Held"):raise ValueError("Invalid reimbursement decision.")
    if not note.strip():raise ValueError("Record a review note for the reimbursement.")
    with connect() as c:
        c.execute("BEGIN IMMEDIATE")
        rb=c.execute("""SELECT rb.* FROM reimbursements rb JOIN expenses e ON e.id=rb.expense_id JOIN trips t ON t.id=e.trip_id
            WHERE rb.expense_id=? AND t.owner_id=?""",(expense_id,owner_id)).fetchone()
        if not rb or rb["status"] not in ("Pending","Held"):raise ValueError("Reimbursement not available or already finalized.")
        ref="SIM-"+uid("REIMB") if action=="Approved" else ""
        c.execute("UPDATE reimbursements SET status=?,reference=?,review_note=?,reviewed_at=? WHERE expense_id=?",(action,ref,note,now(),expense_id))
        audit(c,"Reimbursement "+action.lower(),expense_id,f"INR {rb['amount']:,.2f}; {ref}; {note}",actor,owner_id)
        return ref if ref else action

def create_trip(driver,vehicle,origin,dest,km,budget,*,owner_id=DEFAULT_OWNER):
    with connect() as c:
        c.execute("BEGIN IMMEDIATE")
        if not c.execute("SELECT 1 FROM drivers WHERE id=? AND owner_id=?",(driver,owner_id)).fetchone() or not c.execute("SELECT 1 FROM vehicles WHERE id=? AND owner_id=?",(vehicle,owner_id)).fetchone():raise ValueError("Driver and vehicle must belong to this organization.")
        if c.execute("SELECT 1 FROM trips WHERE status='Active' AND (driver_id=? OR vehicle_id=?)",(driver,vehicle)).fetchone():raise ValueError("Driver or vehicle already has an active trip.")
        if km<=0 or budget<=0 or not origin.strip() or not dest.strip() or origin.strip().lower()==dest.strip().lower():raise ValueError("Enter distinct locations, positive distance and budget.")
        tid=uid("TRP")
        c.execute("INSERT INTO trips(id,vehicle_id,driver_id,origin,destination,km,start_date,status,budget,owner_id) VALUES (?,?,?,?,?,?,?,?,?,?)",(tid,vehicle,driver,origin.strip(),dest.strip(),km,str(TODAY),"Active",budget,owner_id))
        audit(c,"Trip allocated",tid,f"INR {budget:,.2f}","Transport Owner",owner_id)
        return tid

def close_trip(trip,*,owner_id=DEFAULT_OWNER,actor="Transport Owner"):
    with connect() as c:
        c.execute("BEGIN IMMEDIATE")
        _trip(c,trip,owner_id)
        if c.execute("SELECT 1 FROM requests WHERE trip_id=? AND status IN ('Pending','Held')",(trip,)).fetchone():raise ValueError("Resolve open emergency requests first.")
        if c.execute("SELECT 1 FROM reimbursements rb JOIN expenses e ON e.id=rb.expense_id WHERE e.trip_id=? AND rb.status IN ('Pending','Held')",(trip,)).fetchone():raise ValueError("Resolve open self-funded reimbursements first.")
        c.execute("UPDATE trips SET status='Completed' WHERE id=? AND owner_id=?",(trip,owner_id))
        audit(c,"Trip reconciled",trip,"Trip closed; residual balance reported (no actual sweep)",actor,owner_id)

def apply_finance(product,amount,tenure,details,*,owner_id=DEFAULT_OWNER):
    if amount<=0 or tenure<=0:raise ValueError("Amount and tenure must be positive.")
    aid=uid("FIN")
    with connect() as c:
        c.execute("BEGIN IMMEDIATE")
        if not c.execute("SELECT 1 FROM owners WHERE id=?",(owner_id,)).fetchone():raise ValueError("Unknown organization.")
        if product=="Bill discounting":
            invoice_id=details.get("invoice_id")
            if not c.execute("SELECT 1 FROM receivables WHERE id=? AND owner_id=? AND status='Unpaid'",(invoice_id,owner_id)).fetchone():raise ValueError("Select this organization's unpaid invoice.")
            for row in c.execute("SELECT details FROM applications WHERE owner_id=? AND product='Bill discounting'",(owner_id,)):
                if json.loads(row["details"]).get("invoice_id")==invoice_id:raise ValueError("An enquiry already exists for this invoice.")
        c.execute("INSERT INTO applications(id,product,amount,tenure,created_at,status,details,owner_id) VALUES (?,?,?,?,?,?,?,?)",(aid,product,amount,tenure,now(),"Enquiry recorded",json.dumps(details),owner_id))
        audit(c,"Finance enquiry",aid,f"{product}: INR {amount:,.2f}","Transport Owner",owner_id)
    return aid
