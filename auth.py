"""Local POC accounts. Demo credentials are intentionally public; new passwords are salted hashes."""
import hashlib
import hmac
import re
import secrets
import sqlite3
import data as db

DEMO_PASSWORD = "Demo@123"
ROLES = ("Transport Owner", "Driver")
PORTAL_ROLES = ("OurAdmin", "Lender")
ITERATIONS = 310_000
USERNAME = re.compile(r"[a-z0-9][a-z0-9_.@-]{2,79}")

def init():
    with db.connect() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS accounts(
            username TEXT PRIMARY KEY COLLATE NOCASE, display_name TEXT NOT NULL,
            owner_id TEXT NOT NULL REFERENCES owners(id), role TEXT NOT NULL,
            driver_id TEXT REFERENCES drivers(id), salt TEXT NOT NULL, password_hash TEXT NOT NULL,
            created_at TEXT NOT NULL)""")
        c.execute("CREATE INDEX IF NOT EXISTS accounts_owner ON accounts(owner_id)")
        c.execute("""CREATE TABLE IF NOT EXISTS portal_accounts(
            username TEXT PRIMARY KEY COLLATE NOCASE, display_name TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('OurAdmin','Lender')), partner_id TEXT,
            salt TEXT NOT NULL,password_hash TEXT NOT NULL,created_at TEXT NOT NULL)""")

def _hash(password, salt):
    return hashlib.pbkdf2_hmac("sha256",password.encode("utf-8"),bytes.fromhex(salt),ITERATIONS).hex()

def _normalize(username):
    return str(username).strip().lower()

def _demo_identity(username):
    """Only the original hundred synthetic organizations have published demo logins."""
    u = _normalize(username)
    match = re.fullmatch(r"owner\.(fo-\d{3})",u)
    if match:
        tenant=match[1].upper()
        if not 1<=int(tenant[3:])<=100:return None
        with db.connect() as c:
            row=c.execute("SELECT owner_name FROM owners WHERE id=?",(tenant,)).fetchone()
        if row:
            return dict(username=u,display_name=row["owner_name"] or ROLES[0],owner_id=tenant,role=ROLES[0],driver_id=None,demo=True)
    if u.startswith("driver."):
        did=u[7:].upper()
        with db.connect() as c:
            row=c.execute("SELECT id,name,owner_id FROM drivers WHERE id=?",(did,)).fetchone()
        if row and re.fullmatch(r"FO-\d{3}",row["owner_id"]) and 1<=int(row["owner_id"][3:])<=100:
            return dict(username=u,display_name=row["name"],owner_id=row["owner_id"],role=ROLES[1],driver_id=row["id"],demo=True)
    return None

def identity(username):
    u=_normalize(username)
    with db.connect() as c:
        row=c.execute("SELECT username,display_name,owner_id,role,driver_id FROM accounts WHERE username=?",(u,)).fetchone()
        portal=c.execute("SELECT username,display_name,role,partner_id FROM portal_accounts WHERE username=?",(u,)).fetchone()
    # Retain historical account rows, but do not grant retired roles a live session.
    if row:return dict(row,demo=False) if row["role"] in ROLES else None
    if portal:return dict(portal,owner_id=None,driver_id=None,demo=False)
    return _demo_identity(u)

def authenticate(username,password):
    if not isinstance(password,str) or len(password)>128:return None
    u=_normalize(username)
    with db.connect() as c:
        row=c.execute("SELECT * FROM accounts WHERE username=?",(u,)).fetchone()
        portal=c.execute("SELECT salt,password_hash FROM portal_accounts WHERE username=?",(u,)).fetchone()
    if row:
        if row["role"] not in ROLES:return None
        valid=hmac.compare_digest(_hash(password,row["salt"]),row["password_hash"])
        return identity(u) if valid else None
    if portal:
        return identity(u) if hmac.compare_digest(_hash(password,portal["salt"]),portal["password_hash"]) else None
    demo=_demo_identity(u)
    return demo if demo and hmac.compare_digest(password.encode("utf-8"),DEMO_PASSWORD.encode("utf-8")) else None

def _validate(username,password,display_name):
    u=_normalize(username)
    if not USERNAME.fullmatch(u):raise ValueError("Use a username of 3–80 English letters, numbers, dots, @, hyphens or underscores.")
    if u.startswith(("owner.","driver.","finance.","admin.","lender.")):raise ValueError("These username prefixes are reserved for demo, partner or retired accounts.")
    if len(password)<8 or len(password)>128:raise ValueError("Choose a password of 8–128 characters.")
    if not str(display_name).strip():raise ValueError("Enter a name.")
    return u

def _insert(c,u,password,name,owner,role,driver=None):
    salt=secrets.token_hex(16)
    try:
        c.execute("INSERT INTO accounts VALUES (?,?,?,?,?,?,?,?)",(u,name.strip(),owner,role,driver,salt,_hash(password,salt),db.now()))
    except sqlite3.IntegrityError as e:
        raise ValueError("Username is already in use. Choose another.") from e

def create_transport_account(username,password,name,company,city):
    u=_validate(username,password,name)
    if not company.strip() or not city.strip():raise ValueError("Enter the transport business name and city.")
    with db.connect() as c:
        c.execute("BEGIN IMMEDIATE")
        if c.execute("SELECT 1 FROM accounts WHERE username=?",(u,)).fetchone():raise ValueError("Username is already in use.")
        seq=max(int(x[0].split("-")[1]) for x in c.execute("SELECT id FROM owners WHERE id GLOB 'FO-[0-9]*'"))+1
        owner=f"FO-{seq:03}"
        db._seed_owner(c,seq,owner,vehicle_count=20,company_name=company.strip(),company_city=city.strip(),contact_name=name.strip())
        _insert(c,u,password,name,owner,ROLES[0])
        db.audit(c,"Account created",u,"New transport workspace","Transport Owner",owner)
    return u

def create_team_account(owner_username,username,password,display_name,role,driver_id=None):
    actor=identity(owner_username)
    if not actor or actor["role"]!=ROLES[0]:raise ValueError("Only the transport owner can create team accounts.")
    if role!="Driver":raise ValueError("Only Driver accounts can be created by transport owners.")
    u=_validate(username,password,display_name);owner=actor["owner_id"]
    with db.connect() as c:
        c.execute("BEGIN IMMEDIATE")
        d=c.execute("SELECT name FROM drivers WHERE id=? AND owner_id=?",(driver_id,owner)).fetchone()
        if not d:raise ValueError("Choose a driver in this transport business.")
        display_name=d["name"]
        _insert(c,u,password,display_name,owner,role,driver_id)
        db.audit(c,"Team account created",u,f"{role} account",actor["display_name"],owner)
    return u

def team_accounts(owner_username):
    actor=identity(owner_username)
    if not actor or actor["role"]!=ROLES[0]:raise ValueError("Only the transport owner can see team accounts.")
    return db.query("SELECT username,display_name,role,driver_id,created_at FROM accounts WHERE owner_id=? AND role='Driver' ORDER BY created_at DESC",(actor["owner_id"],))

def create_portal_account(c,username,password,name,role,partner_id=None):
    """Internal helper; caller must authorize onboarding before invoking this."""
    u=_normalize(username)
    if not USERNAME.fullmatch(u) or not u.startswith("lender." if role=="Lender" else "admin."):
        raise ValueError("Use a valid lender. or admin. username for the appropriate portal.")
    if role not in PORTAL_ROLES or (role=="Lender" and not partner_id):raise ValueError("Invalid portal role or partner.")
    if not isinstance(password,str) or not 8<=len(password)<=128 or not name.strip():raise ValueError("Enter a display name and password of 8–128 characters.")
    if c.execute("SELECT 1 FROM accounts WHERE username=?",(u,)).fetchone() or c.execute("SELECT 1 FROM portal_accounts WHERE username=?",(u,)).fetchone():raise ValueError("Username is already in use.")
    salt=secrets.token_hex(16)
    c.execute("INSERT INTO portal_accounts VALUES (?,?,?,?,?,?,?)",(u,name.strip(),role,partner_id,salt,_hash(password,salt),db.now()))
    return u
