import html, json, io, math
from datetime import date, timedelta
from pathlib import Path
import pandas as pd
import numpy as np
import streamlit as st
import plotly.express as px
import plotly.graph_objects as go
from PIL import Image, ImageDraw, ImageFont
import data as db
import intelligence as ai
import ledger_intelligence as li
import approval_queue as aq
import auth
import lending as lf
from lending_portal import render_portal, owner_pipeline
from proofs import EXTENSIONS
from landing import render_landing
from branding import DESCRIPTION, DESCRIPTION_HTML, SLOGAN_HTML, PAGE_TITLE, workspace_hero_class

st.set_page_config(page_title=PAGE_TITLE,page_icon="🚚",layout="wide",initial_sidebar_state="collapsed")
# Keep the visual system separate from the transaction and intelligence modules.
st.markdown("<style>"+Path(__file__).with_name("ui.css").read_text(encoding="utf-8")+"</style>",unsafe_allow_html=True)

TEAL="#08796f"; NAVY="#274651"; BLUE="#326594"; GOLD="#be872e"; RED="#bd4654"; GRAY="#8b9fa5"
PALETTE=[TEAL,BLUE,GOLD,NAVY,"#8067a2",GRAY,RED]
def money(x):
    x=float(x)
    if abs(x)>=1e7:return f"₹{x/1e7:,.2f} Cr"
    if abs(x)>=1e5:return f"₹{x/1e5:,.2f} L"
    return f"₹{x:,.0f}"
def fullmoney(x): return f"₹{float(x):,.2f}"
def esc(x):return html.escape(str(x))
def section(title,subtitle=""):
    st.markdown(f'<div class="sec">{esc(title)}</div>'+ (f'<div class="sub">{esc(subtitle)}</div>' if subtitle else ''),unsafe_allow_html=True)

def page_heading(title,subtitle=""):
    st.markdown(f'<div class="page-heading"><h2>{esc(title)}</h2>'+ (f'<p>{esc(subtitle)}</p>' if subtitle else '')+'</div>',unsafe_allow_html=True)

# Display-only components. Inputs, callbacks, validation, and DB writes remain native Streamlit.
HIGHLIGHTS={"Available trip balance","Available balance","Monthly EMI","Immediate net proceeds","Monthly revenue","Predicted spend","Recommended trip budget","Money released","Recorded trip cost","Ready to close","Residual wallet balance","Total trip cost","Active wallet balance","Settled payments","Credit readiness","Approved requests","Approved claims","Reimbursed amount"}
WARNINGS={"Open requests","Open","Open value","Open flagged requests","Review-required merchants","Merchants to review","Spend at merchants to review","Over-budget trips","Emergency requests","Self-funded claims","Pending reimbursement","Awaiting reimbursement","Action required","Open claims"}
DANGERS={"High risk","High-risk exposure","High-risk share","High-risk claims","Flagged high risk","High-risk emergency requests","Rejected claims","Rejected requests"}
def metric_row(items):
    cards=[]
    for label,value,detail in items:
        color="focus" if label in HIGHLIGHTS else "warning" if label in WARNINGS else "danger" if label in DANGERS else ""
        cards.append(f'<div class="kpi-card {color}"><div class="kpi-label">{esc(label)}</div><div class="kpi-value">{esc(value)}</div><div class="kpi-detail">{esc(detail) if detail is not None else ""}</div></div>')
    st.markdown('<div class="kpi-grid">'+"".join(cards)+'</div>',unsafe_allow_html=True)

def utilization(spent,total,label="Fleet-wide utilization"):
    ratio=100*spent/total if total else 0
    st.markdown(f'<div class="util-wrap"><div class="util-top"><strong>{esc(label)}</strong><span>{ratio:.1f}% of funded amount</span></div><div class="util-bar" role="progressbar" aria-valuenow="{max(0,min(ratio,100)):.0f}" aria-valuemin="0" aria-valuemax="100"><div class="util-fill" style="width:{max(0,min(ratio,100)):.2f}%"></div></div><div class="util-foot"><span>Spent <b>{esc(money(spent))}</b></span><span>Available <b>{esc(money(total-spent))}</b></span></div></div>',unsafe_allow_html=True)

def findings_panel(checks):
    rows=[]
    for c in checks:
        points=c.get("points",0)
        mode="high" if points>=20 else "review" if points else ""
        icon="!" if points else "✓"
        rows.append(f'<div class="finding"><div class="finding-icon {mode}">{icon}</div><div><div class="finding-name">{esc(c["check"])}</div><div class="finding-detail">{esc(c["detail"])}</div></div><div class="finding-points {"high" if mode=="high" else "warn" if points else ""}">+{esc(points)}</div></div>')
    if rows:st.markdown('<div class="finding-list">'+"".join(rows)+'</div>',unsafe_allow_html=True)
    else:st.caption("No validation findings recorded.")

def evidence_fields(values):
    fields=[]
    for k,v in values.items():
        if k=="text":continue
        label=k.replace("_"," ").capitalize()
        value=fullmoney(v) if k=="amount" and isinstance(v,(int,float)) else v if v not in (None,"") else "Not available"
        fields.append(f'<div class="meta-item"><div class="meta-key">{esc(label)}</div><div class="meta-val">{esc(value)}</div></div>')
    if fields:st.markdown('<div class="meta-grid">'+"".join(fields)+'</div>',unsafe_allow_html=True)
    else:st.caption("No extracted fields available.")

def plot(fig,height=315,key=None):
    is_pie=any(t.type=="pie" for t in fig.data)
    is_gauge=any(t.type=="indicator" for t in fig.data)
    fig.update_layout(
        height=height+18,margin=dict(l=10,r=10,t=18,b=56 if len(fig.data)>1 or is_pie else 34),
        paper_bgcolor="rgba(0,0,0,0)",plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color="#30434b",family="Inter, Segoe UI, Arial, sans-serif",size=13),
        legend=dict(orientation="h",x=0,y=-.15,yanchor="top",font=dict(size=12)),
        hoverlabel=dict(bgcolor="#fff",bordercolor="#dce5ee",font_color=NAVY),
        bargap=.38,uniformtext=dict(minsize=11,mode="hide")
    )
    if is_pie:
        fig.update_traces(marker=dict(line=dict(color="#ffffff",width=2)),hovertemplate="%{label}<br>₹%{value:,.0f} · %{percent}<extra></extra>",selector=dict(type="pie"))
        fig.update_layout(legend=dict(orientation="h",x=.5,xanchor="center",y=-.10,yanchor="top"))
    if is_gauge:
        fig.update_layout(margin=dict(l=20,r=20,t=24,b=12))
    else:
        horizontal=any(t.type=="bar" and t.orientation=="h" for t in fig.data)
        fig.update_xaxes(showgrid=horizontal,gridcolor="#e3e9ea",zeroline=False,automargin=True,tickfont=dict(size=12))
        fig.update_yaxes(showgrid=not horizontal,gridcolor="#e3e9ea",zeroline=False,automargin=True,tickfont=dict(size=12))
        axis_labels={"amount":"Amount (₹)","spend":"Spend (₹)","risk":"Risk score / 100","cost_per_km":"Cost per km (₹)","category":"","route":"","kind":"","name":"","risk_band":"","count":"Requests"}
        for axis in (fig.layout.xaxis,fig.layout.yaxis):
            title=axis.title.text
            if title in axis_labels:axis.title.text=axis_labels[title]
            elif title and "_" in title:axis.title.text=title.replace("_"," ").capitalize()
            axis.title.font=dict(size=12,color="#4b5c65")
        if hasattr(fig.layout,"xaxis") and fig.layout.xaxis.tickprefix=="₹":fig.update_xaxes(hoverformat=",.0f")
        if hasattr(fig.layout,"yaxis") and fig.layout.yaxis.tickprefix=="₹":fig.update_yaxes(hoverformat=",.0f")
    st.plotly_chart(fig,width="stretch",config={"displayModeBar":False,"responsive":True},key=key)

COLUMN_LABELS={"id":"ID","plate":"Vehicle","risk":"Risk / 100","risk_band":"Risk band","upi":"UPI ID","method":"Payment method","km":"Distance (km)","cost_per_km":"Cost / km","fleet_avg":"Fleet avg. / km","avg_risk":"Avg. risk","variance_pct":"Variance %","p95":"95th percentile","created_at":"Created at","start_date":"Start date","expense_date":"Expense date","tenure":"Tenure (days)","readiness":"Closure readiness","open_requests":"Open emergency requests","open_claims":"Open self-funded claims","related_item":"Related request / expense","related_record":"Related record","related_reference":"Record reference","link_status":"Record link","activity_detail":"Activity detail","performed_by":"Performed by","wallet_spent":"Company-funded spend","balance":"Residual wallet balance","total_funds":"Total allocated funds"}
def table(df,cols=None,moneycols=(),key=None):
    df=df.copy() if cols is None else df[cols].copy()
    cfg={x:COLUMN_LABELS.get(x,x.replace("_"," ").title()) for x in df.columns}
    for x in moneycols:
        if x in df:cfg[x]=st.column_config.NumberColumn(COLUMN_LABELS.get(x,x.replace("_"," ").title()),format="₹ %.2f")
    for x in ["risk","avg_risk"]:
        if x in df:cfg[x]=st.column_config.NumberColumn(COLUMN_LABELS.get(x,x),format="%.0f")
    if "variance_pct" in df:cfg["variance_pct"]=st.column_config.NumberColumn("Variance %",format="%.1f%%")
    # Compact table heights keep information visible without pushing every subsequent chart down.
    height=max(128,min(410,44+40*len(df)))
    # Color only the smaller operational worklists; avoid styling thousands of ledger rows.
    display=df
    if 0<len(df)<=500 and any(x in df for x in ("status","risk_band","risk","verified","readiness")):
        if "verified" in df:
            df["verified"]=df["verified"].map({1:"Known in directory",0:"Details to check"}).fillna("Not recorded")
            cfg["verified"]="Directory status"
        style=df.style
        def signal(v):
            if v in ("Approved","Active","Simulated settled","Low","Known in directory","Ready to close"):return "color:#096c60;background-color:#e4f4ef;font-weight:600"
            if v in ("Pending","Held","Review","Review required","Details to check","Unpaid","Action required"):return "color:#956016;background-color:#fff2d7;font-weight:600"
            if v in ("Rejected","High"):return "color:#a63446;background-color:#fce7eb;font-weight:600"
            if v in ("Completed","Enquiry recorded"):return "color:#315d8a;background-color:#e7eff9;font-weight:600"
            return ""
        def score_style(v):
            if pd.isna(v):return ""
            return signal("High" if v>=60 else "Review" if v>=25 else "Low")
        for x in ("status","risk_band","verified","readiness"):
            if x in df:
                style=style.map(signal,subset=[x]) if hasattr(style,"map") else style.applymap(signal,subset=[x])
        if "risk" in df:
            style=style.map(score_style,subset=["risk"]) if hasattr(style,"map") else style.applymap(score_style,subset=["risk"])
        display=style
    st.dataframe(display,hide_index=True,width="stretch",column_config=cfg,height=height,row_height=40,key=key)

def download(df,label,key):
    st.download_button(label,df.to_csv(index=False).encode("utf-8"),file_name=f"{key}.csv",mime="text/csv",key=key)
def risk_level(x):return "Low" if x<25 else "Review" if x<60 else "High"
def badge(text,color="#0f766e"):
    tone,fill=("#a63446","#fce7eb") if color==RED else ("#825410","#fff2d7") if color==GOLD else ("#075e58","#e1f3ee") if color==TEAL or color=="#0f766e" else (color,"#e9eff1")
    st.markdown(f'<span class="pill" style="background:{fill};color:{tone}">{esc(text)}</span>',unsafe_allow_html=True)
def risk_gauge(score,title="Expense risk"):
    score=max(0,min(100,float(score)))
    band=risk_level(score)
    mode={"Low":"low","Review":"review","High":"high"}[band]
    guidance={"Low":"Check the request details before approving.","Review":"Read the evidence and risk findings carefully before deciding.","High":"Investigate the warning signs. A review note is required to approve."}[band]
    st.markdown(f'<div class="expense-risk-card {mode}"><div class="risk-card-header"><span>{esc(title)}</span><span class="risk-band-label">{band} risk</span></div><div class="risk-card-number">{score:.0f}<span> / 100</span></div><div class="risk-score-track" role="meter" aria-label="Expense risk {score:.0f} out of 100" aria-valuenow="{score:.0f}" aria-valuemin="0" aria-valuemax="100"><i style="left:{score:.2f}%"></i></div><div class="risk-score-ranges"><span>0–24 · Low</span><span>25–59 · Review</span><span>60–100 · High</span></div><p>{esc(guidance)}</p><small>Rule-based review score, not proof of fraud or a probability of default.</small></div>',unsafe_allow_html=True)
def handle(fn,ok):
    try:
        res=fn()
        st.session_state["flash"]=f"{ok}{': '+str(res) if res else ''}"
        st.rerun()
    except (ValueError,RuntimeError) as e:st.error(str(e))

def begin_session(username):
    st.session_state.clear()
    st.session_state["signed_in_user"]=username
    st.rerun()

def open_auth(mode):
    # A native button callback runs before the next render, so the chosen form
    # is ready on the very first authentication screen.
    st.session_state["public_page"]="auth"
    st.session_state["auth_entry_mode"]=mode
    # Explicitly reset a retained keyed selection when re-entering auth.
    st.session_state["auth_mode"]=mode


def return_home():
    st.session_state["public_page"]="home"
    st.session_state.pop("signed_in_user",None)
    st.session_state.pop("auth_entry_mode",None)
    st.session_state.pop("auth_mode",None)


def login_page():
    # One focused, centered sign-in card. Native inputs preserve accessibility
    # and keyboard navigation without custom JavaScript or fixed positioning.
    with st.container(key="auth_screen"):
        st.button("← Back to home",key="auth_back_home",on_click=return_home)
        with st.container(border=False,key="auth_form"):
            st.markdown(f"""
            <div class="auth-brand"><div class="auth-mark">RF</div><div><h1 class="auth-name">RaahiFin</h1><p class="auth-tagline">{DESCRIPTION_HTML}</p><p class="brand-slogan">{SLOGAN_HTML}</p></div></div>
            """,unsafe_allow_html=True)
            mode=st.segmented_control("Account",["Login","Create account"],default=st.session_state.get("auth_entry_mode","Login") if "auth_mode" not in st.session_state else None,key="auth_mode",label_visibility="collapsed",width="stretch") or "Login"
            if mode=="Create account":
                st.markdown('<div class="auth-heading"><h2>Create your account</h2><p>Set up your transport business workspace.</p></div>',unsafe_allow_html=True)
                with st.form("create_account",border=False):
                    name=st.text_input("Your name",key="signup_name")
                    company_name=st.text_input("Transport business name",key="signup_company")
                    city=st.text_input("City",key="signup_city")
                    username=st.text_input("Choose username",key="signup_user")
                    pw=st.text_input("Choose password (at least 8 characters)",type="password",key="signup_pw")
                    confirm=st.text_input("Confirm password",type="password",key="signup_confirm")
                    submitted=st.form_submit_button("Create account",type="primary",width="stretch")
                if submitted:
                    try:
                        if pw!=confirm:raise ValueError("Passwords do not match.")
                        new_user=auth.create_transport_account(username,pw,name,company_name,city)
                        begin_session(new_user)
                    except ValueError as e:st.error(str(e))
                st.caption("Includes 20 synthetic vehicles. Add driver accounts from Team accounts after signing in.")
            else:
                st.markdown('<div class="auth-heading"><h2>Welcome back</h2><p>Sign in to your RaahiFin workspace.</p></div>',unsafe_allow_html=True)
                with st.form("login",border=False):
                    username=st.text_input("Username",key="login_user",placeholder="Enter username")
                    pw=st.text_input("Password",type="password",key="login_pw",placeholder="Enter password")
                    submitted=st.form_submit_button("Login",type="primary",width="stretch")
                if submitted:
                    account=auth.authenticate(username,pw)
                    if account:begin_session(account["username"])
                    else:st.error("Incorrect username or password. Check your details and try again.")
        # Credentials remain visible for the POC, but are visually subordinate
        # to the actual sign-in card. No account selectors or demo login actions.
        if mode!="Create account":
            st.markdown(f'<div class="test-login-reference"><div class="test-login-title">Test credentials <span>· POC only</span></div><div class="test-login-grid"><span>Transport Owner</span><code>owner.fo-001</code><span>Driver</span><code>driver.d001</code><span>OurAdmin</span><code>admin.raahifin</code><span>Lender · Setu</span><code>lender.setu</code><span>Lender · Kavach</span><code>lender.kavach</code><span>Password (all)</span><code>{esc(auth.DEMO_PASSWORD)}</code></div></div>',unsafe_allow_html=True)
        st.markdown('<div class="auth-footer"><span class="auth-indicator"></span> Simulation mode · No real payments</div>',unsafe_allow_html=True)

# The public introduction needs no seed data or account lookup. Initialize and
# access the local demo repository only after entering auth or a signed-in session.
if not st.session_state.get("signed_in_user") and st.session_state.get("public_page","home")!="auth":
    render_landing(open_auth)
    st.stop()

db.init()
auth.init()
lf.init()
account=auth.identity(st.session_state.get("signed_in_user","")) if st.session_state.get("signed_in_user") else None
if not account:
    login_page()
    st.stop()
if account["role"] in auth.PORTAL_ROLES:
    render_portal(account)
    st.stop()
if account["role"] not in auth.ROLES:
    st.session_state.clear()
    st.rerun()
owner_id=account["owner_id"];role=account["role"];driver_id=account["driver_id"]
company=db.owners_df().set_index("id").loc[owner_id]
trips=db.trips_df(owner_id); active=trips[trips.status=="Active"]; requests=db.requests_df(owner_id); expenses=db.expense_df(owner_id); payments=db.payment_df(owner_id); reimbursements=db.reimbursement_df(owner_id)
merchants=db.query("SELECT * FROM merchants WHERE owner_id=? ORDER BY name",(owner_id,)); drivers=db.query("SELECT * FROM drivers WHERE owner_id=? ORDER BY name",(owner_id,)); vehicles=db.query("SELECT * FROM vehicles WHERE owner_id=? ORDER BY plate",(owner_id,))
mmap=merchants.set_index("id").name.to_dict(); tmap=trips.set_index("id").apply(lambda x:f"{x.plate} | {x.origin} → {x.destination} | {x.driver}",axis=1).to_dict()
pending=requests[requests.status.isin(["Pending","Held"])]
pending_reimbursements=reimbursements[reimbursements.status.isin(["Pending","Held"])]
na_merchant=merchants.loc[merchants.category=="NA","id"].iloc[0]
my_trips=trips[trips.driver_id==driver_id] if role=="Driver" else trips.iloc[0:0]
my_trip_ids=set(my_trips.id)
my_active=my_trips[my_trips.status=="Active"]
my_requests=requests[requests.trip_id.isin(my_trip_ids)]
my_expenses=expenses[expenses.trip_id.isin(my_trip_ids)]
my_payments=payments[payments.trip_id.isin(my_trip_ids)]
my_reimbursements=reimbursements[reimbursements.trip_id.isin(my_trip_ids)]
my_pending=my_requests[my_requests.status.isin(["Pending","Held"])]
driver_trip_id=None
hero_subtitle=DESCRIPTION
head,logout=st.columns([5,1],vertical_alignment="center")
with head:
    st.markdown(f'<div class="top-account"><div class="top-logo">RF</div><div><b>{esc(company["name"])}</b><span>{esc(account["display_name"])} · {esc(account["username"])}</span></div><div class="top-role">{esc(role)}</div></div>',unsafe_allow_html=True)
with logout:
    if st.button("Log out",key="logout",width="stretch"):
        st.session_state.clear();st.rerun()
st.markdown(f'<div class="hero {workspace_hero_class(role)}"><div class="hero-main"><h1>RaahiFin</h1><p>{esc(hero_subtitle)}</p><p class="brand-slogan">{SLOGAN_HTML}</p></div><div class="hero-meta"><span class="hero-tag"><span class="dot"></span> Simulation mode · Illustrative data</span><span class="hero-role">{esc(role)} · {esc(owner_id)}</span></div></div>',unsafe_allow_html=True)
if role=="Driver" and not my_active.empty:
    driver_trip_id=st.selectbox("My active trip",my_active.id.tolist(),format_func=lambda x:tmap[x],key="my_active_trip")
if "flash" in st.session_state: st.success(st.session_state.pop("flash"))
# A keyed wrapper makes the three product phases distinct from the inner workstream tabs.
with st.container(key="product_phases"):
    if role=="Driver":
        phase1,phase2,phase3=st.tabs(["**My Trip & Wallet**","**Expenses & Emergency Funding**","**My Requests & Payments**"])
    else:
        phase1,phase2,phase3=st.tabs(["**Fleet Expense Management**","**Fleet Financial Intelligence**","**Fleet Embedded Finance**"])

def overview():
    page_heading("Fleet expense overview","Current active trips plus recorded emergency requests. Additional funding is distinguished from actual spend.")
    budget=active.budget.sum(); funding=active.emergency_funding.sum(); spent=active.spent.sum(); wallet_spent=active.wallet_spent.sum()
    metric_row([("Active vehicles",active.vehicle_id.nunique(),f"of {len(vehicles)} fleet vehicles"),("Trip funding",money(budget+funding),"Initial + emergency"),("Recorded expenses",money(spent),"Booked trip spend"),("Available trip balance",money(active.balance.sum()),"Across active trips"),("Open requests",len(pending),money(pending.amount.sum())+" requested")])
    a,b=st.columns([1.05,1])
    with a,st.container(border=True):
        section("Spending by category","Active trips")
        ee=expenses[expenses.trip_id.isin(active.id)].groupby("category",as_index=False).amount.sum()
        fig=px.pie(ee,names="category",values="amount",hole=.64,color_discrete_sequence=PALETTE)
        fig.update_traces(textposition="inside",textinfo="percent")
        fig.add_annotation(text=f"<b>{money(ee.amount.sum())}</b><br><span style='font-size:11px'>recorded spend</span>",x=.5,y=.5,showarrow=False,font_size=18,font_color=NAVY)
        plot(fig,335)
    with b,st.container(border=True):
        section("Funding utilization","Available funds and largest active trip allocations")
        utilization(wallet_spent,budget+funding)
        tt=active.assign(total=active.budget+active.emergency_funding).nlargest(5,"total").sort_values("total")
        fig=go.Figure([go.Bar(y=tt.plate,x=tt.wallet_spent,name="Company-funded spend",orientation="h",marker_color=TEAL),go.Bar(y=tt.plate,x=tt.balance.clip(lower=0),name="Remaining",orientation="h",marker_color="#c4d7e7")])
        fig.update_layout(barmode="stack",xaxis_tickprefix="₹");plot(fig,230)
    st.caption(f"Self-funded expenses on active trips: {money(active.self_funded.sum())} · Reimbursements awaiting review: {money(pending_reimbursements.amount.sum())}. Personal spending is not deducted from the trip wallet.")
    section(f"Emergency approval queue · {len(pending)} open","Open a request in Approvals to review evidence and simulate a payment.")
    v=pending.assign(risk_band=pending.risk.map(risk_level)).sort_values(["risk","amount"],ascending=False)
    table(v,["id","driver","plate","category","amount","risk","risk_band","status"],["amount"])
    section("Active fleet")
    table(active,["id","driver","plate","origin","destination","budget","emergency_funding","spent","balance"],["budget","emergency_funding","spent","balance"])

def manage_trips():
    page_heading("Trip management","Allocate budgets and assign available vehicles and drivers.")
    with st.expander("Create trip and allocate funds",expanded=True):
        available_d=drivers[~drivers.id.isin(active.driver_id)];available_v=vehicles[~vehicles.id.isin(active.vehicle_id)]
        if not len(available_d) or not len(available_v): st.info("No free vehicle or driver.")
        else:
            with st.form("create_trip"):
                a,b=st.columns(2)
                d=a.selectbox("Driver",available_d.id.tolist(),format_func=lambda x:available_d.set_index("id").loc[x,"name"]+" · "+x)
                v=b.selectbox("Vehicle",available_v.id.tolist(),format_func=lambda x:available_v.set_index("id").loc[x,"plate"])
                origin=a.text_input("Origin","Bengaluru"); dest=b.text_input("Destination","Hyderabad")
                km=a.number_input("Distance (km)",min_value=1,value=630,step=10); budget=b.number_input("Initial trip advance (₹)",min_value=100,value=24000,step=500)
                submit=st.form_submit_button("Create trip",type="primary")
            if submit:handle(lambda:db.create_trip(d,v,origin,dest,km,budget,owner_id=owner_id),"Trip created")
    with st.container(border=True,key="trip_listing_filters"):
        status=st.selectbox("Trip status",["Active","Completed","All"],key="tripfilter")
    view=trips if status=="All" else trips[trips.status==status]
    table(view,["id","driver","plate","origin","destination","km","start_date","status","budget","emergency_funding","spent","balance"],["budget","emergency_funding","spent","balance"])
    download(view,"Export trips","trips_export")

@st.cache_data(show_spinner=False)
def ocr_cached(raw):return ai.extract_document(raw)
@st.cache_data(show_spinner=False)
def qr_cached(raw):return ai.decode_qr(raw)

def demo_receipt(merchant,invoice,plate,amount):
    im=Image.new("RGB",(740,510),"#ffffff");d=ImageDraw.Draw(im)
    try:
        f=ImageFont.truetype("DejaVuSans.ttf",25); large=ImageFont.truetype("DejaVuSans-Bold.ttf",31)
    except OSError:f=ImageFont.load_default();large=f
    d.rectangle((0,0,740,87),fill="#173651");d.text((30,24),merchant,font=large,fill="white")
    lines=["DEMO REPAIR QUOTATION — NOT A REAL INVOICE",f"Invoice: {invoice}",f"Vehicle: {plate}",f"Date: {date.today()}","Parts & labour",f"Total: INR {amount:,.2f}"]
    for i,l in enumerate(lines):d.text((30,110+i*58),l,font=f,fill="#14253b")
    buf=io.BytesIO();im.save(buf,format="PNG");return buf.getvalue()

def demo_qr(upi,amount):
    try:
        import cv2
        a=cv2.QRCodeEncoder_create().encode(f"upi://pay?pa={upi}&pn=DEMO&am={amount}&cu=INR")
        img=Image.fromarray(a).convert("L");img=img.resize((300,300),Image.Resampling.NEAREST)
        out=io.BytesIO();img.save(out,format="PNG");return out.getvalue()
    except Exception:return None

def driver_home():
    """Driver-facing trip funds and trip brief; never show fleet-wide aggregates."""
    if driver_id is None:
        page_heading("My trip & wallet","Your assigned trips will appear here.")
        return
    name=drivers.set_index("id").loc[driver_id,"name"]
    page_heading(f"Welcome, {name}","Your trip details, available spending funds and recent activity.")
    if driver_trip_id is None:
        st.info("You have no active trip. View your completed trips, expenses and payments in My Requests & Payments.")
        metric_row([("Completed trips",int((my_trips.status=="Completed").sum()),None),("Open requests",len(my_pending),None),("Recorded expenses",money(my_expenses.amount.sum()),"All your trips")])
        return
    t=my_active.set_index("id").loc[driver_trip_id]
    trip_requests=my_requests[my_requests.trip_id==driver_trip_id]
    open_count=len(trip_requests[trip_requests.status.isin(["Pending","Held"])])
    total=t.budget+t.emergency_funding
    st.markdown(f'<div class="driver-route-card"><div class="driver-route-header"><span class="driver-route-id">Trip {esc(driver_trip_id)}</span><span class="driver-route-status"><span class="dot"></span> Active</span></div><div class="driver-route-line"><div class="driver-route-point"><span>From</span><strong>{esc(t.origin)}</strong></div><div class="driver-route-arrow">→</div><div class="driver-route-point"><span>To</span><strong>{esc(t.destination)}</strong></div></div><div class="driver-route-meta"><span>Vehicle <b>{esc(t.plate)}</b></span><span>Distance <b>{int(t.km):,} km</b></span><span>Started <b>{esc(t.start_date)}</b></span></div></div>',unsafe_allow_html=True)
    metric_row([("Available balance",money(t.balance),"Available trip funds"),("Initial advance",money(t.budget),"Allocated by transport owner"),("Emergency funding",money(t.emergency_funding),"Settled simulated payments"),("Recorded spend",money(t.spent),"Expenses booked on this trip"),("Open requests",open_count,"Awaiting a decision"),("Reimbursement due",money(t.pending_reimbursement),"Self-funded claims awaiting review")])
    a,b=st.columns([1,1])
    with a,st.container(border=True):
        section("Trip spending balance","Funds allocated versus expenses recorded")
        utilization(t.wallet_spent,total,label="Trip wallet utilization")
        st.caption("Merchant UPI payments record a funded expense immediately. Card or bank top-ups add funds until you log their spend. Self-funded spending does not reduce trip funds; approved reimbursements are paid separately. This is a demo ledger, not a bank wallet balance.")
    with b,st.container(border=True):
        section("Recent expenses","Your selected active trip")
        e=my_expenses[my_expenses.trip_id==driver_trip_id]
        if e.empty:st.caption("No expenses recorded yet.")
        else:table(e.head(5),["expense_date","category","merchant","amount"],["amount"])
    with st.container(border=True):
        section("Need additional funds?","Use Expenses & Emergency Funding to submit a request to your transport owner.")
        st.markdown("""1. Confirm the trip and choose the expense category.
2. Enter the amount and reason, and attach the receipt or merchant QR.
3. Track the approval and simulated payment in My Requests & Payments.""")
        st.caption("For urgent operational assistance, contact your fleet coordinator. This demo does not contact emergency services or issue real payments.")

def driver_activity():
    """Personal request status, payments and trip history, restricted by driver trip IDs."""
    page_heading("My requests & payments","Track approvals, simulated top-ups and your recorded expenses across assigned trips.")
    if driver_id is None or my_trips.empty:
        st.info("No assigned trips or transactions to display.")
        return
    choice=st.selectbox("Trip history filter",["All my trips"]+my_trips.id.tolist(),format_func=lambda x:x if x=="All my trips" else f"{x} · {tmap[x]}",key="driver_activity_trip")
    r=my_requests if choice=="All my trips" else my_requests[my_requests.trip_id==choice]
    p=my_payments if choice=="All my trips" else my_payments[my_payments.trip_id==choice]
    e=my_expenses if choice=="All my trips" else my_expenses[my_expenses.trip_id==choice]
    t=my_trips if choice=="All my trips" else my_trips[my_trips.id==choice]
    rb=my_reimbursements if choice=="All my trips" else my_reimbursements[my_reimbursements.trip_id==choice]
    metric_row([("Open requests",len(r[r.status.isin(["Pending","Held"])]),"Pending + held"),("Approved requests",int((r.status=="Approved").sum()),None),("Settled payments",money(p.loc[p.status=="Simulated settled","amount"].sum()),"Simulated only"),("Recorded expenses",money(e.amount.sum()),None)])
    req_tab,pay_tab,rb_tab,exp_tab,trip_tab=st.tabs(["Request status","Payments & top-ups","Reimbursements","Expense history","Trip history"])
    with req_tab:
        section("Emergency requests","Select a status to see your owner's decision.")
        status=st.selectbox("Request status",["All","Pending","Held","Approved","Rejected"],key="my_request_status")
        rr=r if status=="All" else r[r.status==status]
        cols=["id","trip_id","created_at","category","amount","status","approved_amount","method","review_note"]
        if rr.empty:st.info("No requests match this filter.")
        else:
            table(rr,cols,["amount","approved_amount"])
            download(rr[cols],"Export my requests","my_requests_csv")
    with pay_tab:
        section("Payment and top-up history","References are simulated and only relate to your assigned trips.")
        cols=["reference","request_id","trip_id","amount","method","status","created_at"]
        if p.empty:st.info("No payments recorded for the selected trips.")
        else:
            table(p,cols,["amount"])
            download(p[cols],"Export my payments","my_payments_csv")
    with rb_tab:
        section("Self-funded expense reimbursement","Your submitted claims and simulated bank-transfer references.")
        cols=["expense_id","trip_id","expense_date","amount","status","reference","review_note"]
        if rb.empty:st.info("No self-funded claims for these trips.")
        else:
            table(rb,cols,["amount"])
            download(rb[cols],"Export my reimbursements","my_reimb_csv")
    with exp_tab:
        section("Recorded expenses")
        cols=["id","trip_id","expense_date","category","merchant","amount","source","reimbursement_status","proof_count","reference"]
        if e.empty:st.info("No expenses recorded for the selected trips.")
        else:
            table(e,cols,["amount"])
            download(e[cols],"Export my expenses","my_expenses_csv")
            evidence_worklist(e,"my_exp",driver_id=driver_id)
    with trip_tab:
        section("Assigned trip history","Review active or completed trips and their remaining recorded funds.")
        cols=["id","plate","origin","destination","km","start_date","status","budget","emergency_funding","spent","self_funded","pending_reimbursement","balance"]
        table(t,cols,["budget","emergency_funding","spent","self_funded","pending_reimbursement","balance"])
        download(t[cols],"Export my trips","my_trips_csv")

def proof_upload(label,key):
    files=st.file_uploader(label,type=EXTENSIONS,accept_multiple_files=True,key=key,help="Images (JPG/PNG/WEBP), video (MP4/MOV/WEBM), PDF or TXT. Up to 5 files; 25 MB per file.")
    return files or []

def upload_payload(files):
    return [(f.name,f.getvalue()) for f in files]

def display_documents(kind,entity_id,namespace,driver_id=None):
    docs=db.list_documents(kind,entity_id,owner_id,driver_id)
    if docs.empty:st.caption("No additional proof files attached.");return
    for doc in docs.itertuples():
        st.markdown(f"**{esc(doc.name)}**")
        st.caption(f"{doc.mime} · {doc.size/1024:,.1f} KB")
        try:
            if doc.mime.startswith("image/"):st.image(Image.open(io.BytesIO(doc.content)),width=320)
            elif doc.mime.startswith("video/"):st.video(doc.content,format=doc.mime)
            elif doc.mime=="text/plain":st.text(doc.content.decode("utf-8",errors="replace")[:2000])
        except Exception:st.warning("Preview unavailable. Download the original proof for review.")
        st.download_button("Download proof",data=doc.content,file_name=doc.name,mime=doc.mime,key=f"{namespace}_{doc.id}")

def evidence_worklist(e,namespace,driver_id=None):
    w=e[e.proof_count>0]
    if w.empty:return
    with st.expander("Review uploaded expense documents"):
        item=st.selectbox("Expense with proof",w.id.tolist(),format_func=lambda x:f"{x} · {w.set_index('id').loc[x,'category']} · {money(w.set_index('id').loc[x,'amount'])}",key=f"proof_select_{namespace}")
        display_documents("expense",item,namespace,driver_id)

def driver_workspace():
    page_heading("Expenses & emergency funding","Record routine spending or send supporting evidence to your transport owner for additional funds.")
    if role!="Driver":return
    allowed=my_active
    if allowed.empty:st.info("No active trip available.");return
    tid=driver_trip_id
    if tid is None or tid not in allowed.id.values:st.info("Select an active assigned trip.");return
    if role=="Driver":st.caption(f"Active trip: {tid} · {tmap[tid]}")
    t=allowed.set_index("id").loc[tid]
    metric_row([("Initial advance",money(t.budget),None),("Emergency funding",money(t.emergency_funding),None),("Recorded spend",money(t.spent),None),("Available balance",money(t.balance),None)])
    routine,emerg=st.tabs(["Record expense","Request emergency funding"])
    with routine:
        with st.container(border=True):
            section("Record a trip expense","A top-up is not an expense until spending is recorded. Merchant payments are posted automatically.")
            cat=st.selectbox("Expense category",db.CATEGORIES,key="routine_cat")
            with st.form("routine"):
                a,b=st.columns(2)
                choices=[na_merchant] if cat=="Unbilled Expenses" else merchants.id.tolist()
                merchant=b.selectbox("Merchant",choices,format_func=lambda x:mmap[x],key="routine_merchant")
                amount=a.number_input("Expense amount (₹)",min_value=1.0,value=500.0,step=100.0,key="routine_amount")
                inv=b.text_input("Invoice reference (optional for unbilled)",key="routine_invoice")
                source=st.selectbox("Funding source",db.SOURCES,key="routine_source")
                note=st.text_area("Expense description / proof context",placeholder="If unbilled or self-funded, explain what was paid for and why no invoice is available, if applicable.",key="routine_note")
                section("Upload Documents","Attach an image, video, PDF or text proof. Required for unbilled and self-funded expenses.")
                files=proof_upload("Upload supporting documents",f"routine_docs_{tid}")
                st.caption("Self Fund records a personal outlay and creates a reimbursement claim. It does not deduct trip wallet funds.")
                submitted=st.form_submit_button("Record expense",type="primary")
            if submitted:handle(lambda:db.log_expense(tid,merchant,cat,amount,inv,source,owner_id=owner_id,driver_id=driver_id,documents=upload_payload(files),note=note),"Expense recorded")
    with emerg:
        left,right=st.columns([1.12,1])
        with left,st.container(border=True):
            section("1. Request details")
            cat=st.selectbox("Category",db.CATEGORIES,index=2,key="em_cat")
            merchant=st.selectbox("Merchant",[na_merchant] if cat=="Unbilled Expenses" else [x for x in merchants.id if x!=na_merchant],format_func=lambda x:mmap[x],key="em_merchant")
            m=merchants.set_index("id").loc[merchant]
            amount=st.number_input("Requested amount (₹)",min_value=1.0,value=8500.0,step=500.0,key="em_amount")
            reason=st.text_area("Reason for emergency","Vehicle requires roadside repair to continue the trip.",key="reason")
            incident_city=st.text_input("Reported incident city",value=m.city,key="incident_"+merchant)
            st.caption("Driver-reported location; not GPS-verified.")
            section("2. Supporting evidence")
            sample=False if cat=="Unbilled Expenses" else st.toggle("Use generated sample invoice and QR",value=True,key="sample")
            if sample:
                version=st.session_state.get("sample_nonce",0)
                if st.button("Generate fresh sample reference",key="new_sample"):
                    st.session_state["sample_nonce"]=version+1;st.rerun()
                inv=f"DEMO-{tid}-{merchant}-{version}"
                raw=demo_receipt(m["name"],inv,t.plate,amount);qrraw=demo_qr(m.upi,amount)
                extracted={"source":"Synthetic sample","merchant":m["name"],"invoice":inv,"amount":amount,"vehicle":t.plate,"text":"Generated demo data (not an OCR authenticity result)."}
                decoded=m.upi; qr_note="Generated non-payable demo QR payload."
                st.image(raw,width=320,caption="Generated specimen · not a real invoice")
                if qrraw:st.image(qrraw,width=115,caption="Demo QR")
                st.download_button("Download sample invoice",raw,"demo_invoice.png","image/png",key="sampledl")
            else:
                upload=st.file_uploader("Invoice photo / image",type=["png","jpg","jpeg","webp"],key="receipt")
                qr_file=st.file_uploader("Merchant QR image",type=["png","jpg","jpeg","webp"],key="qr")
                raw=upload.getvalue() if upload else None;qrraw=qr_file.getvalue() if qr_file else None
                extracted=ocr_cached(raw);decoded,qr_note=qr_cached(qrraw)
                inv=extracted.get("invoice","")
                if raw:
                    try:st.image(Image.open(io.BytesIO(raw)),width=300)
                    except Exception:st.warning("Invalid image.")
                if extracted.get("warning"):st.warning(extracted["warning"])
                if raw:st.caption("OCR extracts available characters only. It does not verify authenticity.")
                with st.expander("OCR output"):
                    st.text(extracted.get("text") or "No text extracted.")
            if sample: actual_inv=inv;upi=decoded
            else:
                actual_inv=st.text_input("Invoice number (confirm manually)",value=inv,key="inv_"+str(hash(raw)))
                upi=st.text_input("Merchant UPI ID (confirm manually)",value=decoded,key="upi_"+str(hash(qrraw)))
                st.caption(qr_note)
            if cat=="Unbilled Expenses":
                st.caption("Merchant NA: no direct merchant UPI payment; owner can approve a driver transfer or card top-up.")
                upi=""
            section("Upload Documents","Attach additional images, video, PDF or text evidence. Unbilled requests require supporting proof.")
            extra_files=proof_upload("Upload supporting documents",f"em_docs_{tid}")
            extracted=dict(extracted);extracted["submitted_upi"]=upi
            extracted["qr_source"]="Generated demo" if sample else "Decoded image" if decoded and upi==decoded else "Manual entry"
            extracted["incident_city"]=incident_city
        score,checks,doc_hash=ai.assess(tid,merchant,cat,amount,actual_inv,raw,extracted,upi,owner_id=owner_id)
        with right,st.container(border=True):
            if role=="Driver":
                section("3. Review your request","Confirm the submitted details before sending them to your transport owner.")
                evidence_fields({"requested_amount":fullmoney(amount),"selected_merchant":m["name"],"invoice_reference":actual_inv,"document_merchant":extracted.get("merchant"),"document_amount":fullmoney(extracted["amount"]) if extracted.get("amount") is not None else "Not extracted","vehicle":extracted.get("vehicle"),"evidence_source":extracted.get("source"),"qr_source":extracted.get("qr_source")})
                if not raw and not extra_files:st.warning("No receipt image or other supporting proof attached. Your transport owner may request evidence.")
                if not upi:st.caption("No merchant payment ID supplied.")
                st.caption("Submitting sends the request and evidence for owner review. OCR and QR decoding do not prove authenticity. Internal risk checks are available to the transport owner.")
            if st.button("Submit emergency request",type="primary",width="stretch",key="submit_em"):
                handle(lambda:db.submit_request(tid,merchant,cat,amount,reason,actual_inv,doc_hash,extracted,score,checks,raw,qrraw,owner_id=owner_id,driver_id=driver_id,documents=upload_payload(extra_files)),"Emergency request submitted")

def approval_queue_breakdown(records,selected):
    counts=aq.queue_counts(records)
    items="".join(f'<span class="queue-count {"queue-current" if stage==selected else ""}"><b>{esc(stage)}</b><strong>{count:,}</strong></span>' for stage,count in counts.items())
    st.markdown(f'<div class="queue-breakdown" aria-label="All status totals">{items}</div>',unsafe_allow_html=True)

def approval_center():
    page_heading("Emergency approval centre","Review evidence, assess risk and approve or hold a simulated payment.")
    with st.container(border=True,key="approvals_filters"):
        fc1,fc2=st.columns([1.5,1])
        with fc1:filter_status=st.segmented_control("Request queue",list(aq.QUEUE_STAGES),default="Open",key="approval_stage") or "Open"
        with fc2:sort=st.selectbox("Prioritize by",["Highest risk","Highest amount","Most recent"],key="approval_sort")
        approval_queue_breakdown(requests,filter_status)
    view=aq.queue_view(requests,filter_status)
    summary=aq.emergency_summary(view,payments)
    metric_row([(f"{filter_status} requests",summary["count"],"Pending + held" if filter_status=="Open" else "Matching selected queue"),
                ("Requested amount",money(summary["requested"]),"Sum of requests in this queue"),
                ("High risk",summary["high_risk"],"Risk score 60 or above in this queue"),
                ("Settled payments",money(summary["settled"]),"Simulated payments linked to these requests")])
    if view.empty:st.info(f"No {filter_status.lower()} requests in this queue.");return
    sortcol={"Highest risk":"risk","Highest amount":"amount","Most recent":"created_at"}[sort]
    view=view.sort_values(sortcol,ascending=False).assign(risk_band=lambda f:f.risk.map(risk_level))
    table(view,["id","driver","plate","category","merchant","amount","risk","risk_band","status"],["amount"],key="approval_queue_table")
    rid=st.selectbox("Review request",view.id.tolist(),format_func=lambda x:f"{x} · {view.set_index('id').loc[x,'driver']} · {money(view.set_index('id').loc[x,'amount'])}",key="review_request")
    r=view.set_index("id").loc[rid]
    a,b=st.columns([1,1])
    with a,st.container(border=True):
        section(f"{rid} · {r.category}",f"{r.driver} | {r.plate} | {r.origin} → {r.destination}")
        badge(r.status,TEAL if r.status=="Approved" else RED if r.status=="Rejected" else GOLD)
        st.metric("Requested amount",fullmoney(r.amount))
        st.write(r.reason)
        st.caption(f"Merchant: {r.merchant} · {r.city} · {r.upi}")
        extracted=json.loads(r.extracted)
        ev=db.query("SELECT e.receipt,e.qr FROM evidence e JOIN requests r ON r.id=e.request_id JOIN trips t ON t.id=r.trip_id WHERE e.request_id=? AND t.owner_id=?",(rid,owner_id))
        if not ev.empty:
            if ev.iloc[0].receipt:
                try:st.image(ev.iloc[0].receipt,width=340,caption="Submitted receipt")
                except Exception:st.warning("Stored receipt cannot be displayed.")
            if ev.iloc[0].qr:
                try:st.image(ev.iloc[0].qr,width=120,caption="Submitted QR")
                except Exception:st.warning("Stored QR cannot be displayed.")
        with st.expander("Extracted evidence",expanded=True):
            evidence_fields(extracted)
        with st.expander("Uploaded proof",expanded=False):
            display_documents("request",rid,"owner_request")
    with b,st.container(border=True):
        risk_gauge(r.risk)
        section("Why this score?","Review the individual recorded rule contributions.")
        findings_panel(json.loads(r.findings))
        if r.status in ("Pending","Held"):
            with st.form("decision_"+rid):
                amt=st.number_input("Approved amount (₹)",min_value=1.0,max_value=float(r.amount),value=float(r.amount),step=100.0)
                method=st.radio("Payment rail",db.METHODS[1:] if r.merchant=="NA" else db.METHODS,horizontal=False)
                note=st.text_area("Review note",placeholder="Required for high-risk approval; record verification or rejection reason.")
                st.caption("Merchant UPI immediately posts an expense. Card/bank top-up adds trip funds; spending is recorded separately.")
                c1,c2,c3=st.columns(3)
                with c1:approve=st.form_submit_button("Approve & simulate",type="primary",width="stretch")
                with c2,st.container(key="approval_hold"):
                    hold=st.form_submit_button("Hold",width="stretch")
                with c3,st.container(key="approval_reject"):
                    reject=st.form_submit_button("Reject",width="stretch")
            if approve or hold or reject:
                action="Approved" if approve else "Held" if hold else "Rejected"
                handle(lambda:db.decide(rid,action,amt,method,note,account["username"],owner_id=owner_id),f"Request {action.lower()}"+(" · simulated payment settled" if approve else ""))
        else:
            st.info(f"Final decision: {r.status} | {money(r.approved_amount)} | {r.method or 'No payment'}")
            st.caption(r.review_note or "No review note.")

def reimbursement_center():
    page_heading("Self-funded reimbursement centre","Review the driver's expense evidence before reimbursing their personal outlay. Reimbursement does not add to the trip wallet.")
    with st.container(border=True,key="reimbursement_filters"):
        status=st.selectbox("Reimbursement status",list(aq.QUEUE_STAGES),key="rb_status")
        approval_queue_breakdown(reimbursements,status)
    view=aq.queue_view(reimbursements,status)
    summary=aq.reimbursement_summary(view)
    metric_row([(f"{status} claims",summary["count"],"Pending + held" if status=="Open" else "Matching selected queue"),
                ("Claimed amount",money(summary["claimed"]),"Sum of claims in this queue"),
                ("Reimbursed amount",money(summary["reimbursed"]),"Simulated bank transfers for these claims")])
    if view.empty:st.info(f"No {status.lower()} self-funded claims in this queue.");return
    table(view,["expense_id","trip_id","driver","category","merchant","amount","status","reference","review_note"],["amount"],key="reimbursement_queue_table")
    eid=st.selectbox("Review self-funded expense",view.expense_id.tolist(),key="rb_select")
    rb=view.set_index("expense_id").loc[eid]
    a,b=st.columns(2)
    with a,st.container(border=True):
        section("Expense proof",f"{rb.driver} · {rb.trip_id}")
        st.write(rb.note or "No expense description.")
        st.metric("Claim amount",fullmoney(rb.amount))
        display_documents("expense",eid,"reimb_review")
    with b,st.container(border=True):
        section("Review decision","Approved claims simulate a transfer back to the driver; no real funds are moved.")
        badge(rb.status,TEAL if rb.status=="Approved" else RED if rb.status=="Rejected" else GOLD)
        if rb.status in ("Pending","Held"):
            with st.form("rb_decision_"+eid):
                note=st.text_area("Reimbursement review note",placeholder="Confirm the proof and reason for decision.")
                approve=st.form_submit_button("Approve & simulate reimbursement",type="primary",width="stretch")
                with st.container(key="reimbursement_hold"):
                    hold=st.form_submit_button("Hold reimbursement",width="stretch")
                with st.container(key="reimbursement_reject"):
                    reject=st.form_submit_button("Reject reimbursement",width="stretch")
            if approve or hold or reject:
                action="Approved" if approve else "Held" if hold else "Rejected"
                handle(lambda:db.decide_reimbursement(eid,action,note,account["username"],owner_id=owner_id),"Reimbursement "+action.lower())
        else:st.info(f"{rb.status} · {rb.reference or 'No payment'}");st.caption(rb.review_note)

def approvals_workspace():
    page_heading("Approvals","One work queue for emergency funds and driver-paid expense claims.")
    approval_type=st.segmented_control("Approval type",["Emergency funding","Self-funded claims"],default="Emergency funding",key="approval_type") or "Emergency funding"
    if approval_type=="Emergency funding":approval_center()
    else:reimbursement_center()

def ledger_filters():
    with st.container(border=True,key="ledger_scope"):
        section("Filter financial records","Select any combination of trip filters. All four workspaces update together.")
        c1,c2,c3=st.columns(3)
        with c1:
            v=st.selectbox("Vehicle",[None]+trips.vehicle_id.drop_duplicates().tolist(),format_func=lambda x:"All vehicles" if x is None else vehicles.set_index("id").loc[x,"plate"],key="ledger_vehicle")
        with c2:
            d=st.selectbox("Driver",[None]+trips.driver_id.drop_duplicates().tolist(),format_func=lambda x:"All drivers" if x is None else f"{drivers.set_index('id').loc[x,'name']} ({x})",key="ledger_driver")
        with c3:
            routes=(trips.origin+" → "+trips.destination).drop_duplicates().sort_values().tolist()
            route=st.selectbox("Route",[None]+routes,format_func=lambda x:x or "All routes",key="ledger_route")
        c4,c5,c6=st.columns(3)
        with c4:
            status=st.selectbox("Trip status",[None,"Active","Completed"],format_func=lambda x:x or "All trip statuses",key="ledger_status")
        scoped=li.trip_scope(trips,vehicle=v,driver=d,route=route,status=status)
        with c5:
            trip=st.selectbox("Trip",[None]+scoped.id.tolist(),format_func=lambda x:"All matching trips" if x is None else f"{x} · {tmap[x]}",key="ledger_trip")
        with c6:
            period=st.selectbox("Transaction / event date",["All time","Last 7 days","Last 30 days","Last 90 days","Custom dates"],key="ledger_period")
        start=end=None
        today=date.today()
        if period=="Custom dates":
            x,y=st.columns(2)
            with x:start=st.date_input("From date",today-timedelta(days=30),key="ledger_date_from")
            with y:end=st.date_input("To date",today,key="ledger_date_to")
            if start>end:st.warning("From date must not be after To date. Date-filtered ledgers will be empty.")
        elif period!="All time":
            start=today-timedelta(days=int(period.split()[1])-1);end=today
        if trip is not None:scoped=scoped[scoped.id.eq(trip)]
        st.markdown(f"**{len(scoped):,} of {len(trips):,} trips** match the filters. Date range applies to payment, expense and audit events; reconciliation always uses the entire selected trip history.")
        return scoped,start,end,any(x is not None for x in (v,d,route,status,trip))

def ledger_breakdown(frame,column,label,key):
    if frame.empty:return
    out=frame.groupby(column,dropna=False).agg(amount=("amount","sum"),transactions=("amount","size")).reset_index().sort_values("amount",ascending=False)
    out[column]=out[column].fillna("Not recorded")
    if column=="plate":out=out.head(8)
    fig=px.bar(out.sort_values("amount"),x="amount",y=column,orientation="h",color_discrete_sequence=[TEAL],labels={"amount":"Amount (₹)",column:label},hover_data=["transactions"])
    fig.update_xaxes(tickprefix="₹")
    plot(fig,max(220,min(380,105+33*len(out))),key=key)

def payment_ledger(scoped,start,end,all_payments):
    section("Payment ledger — where the money went","Tracks recorded emergency fund releases and approved driver reimbursements. Trip advances are allocated budgets, not payment transactions; only simulated settled payments are counted as money released.")
    p=li.date_scope(all_payments[all_payments.trip_id.isin(scoped.id)],"created_at",start,end)
    with st.container(border=True,key="payment_filters"):
        c1,c2,c3=st.columns(3)
        with c1:method=st.selectbox("Payment method",["All"]+db.METHODS+["Reimbursement transfer"],key="payfilter")
        with c2:kind=st.selectbox("Payment purpose",["All","Direct merchant payment","Trip wallet funding","Driver reimbursement"],key="ledger_pay_kind")
        with c3:cat=st.selectbox("Expense category",["All"]+db.CATEGORIES,key="ledger_pay_category")
        x,y=st.columns([2,1])
        with x:q=st.text_input("Find a payment",placeholder="Reference, enquiry/request ID, trip ID, merchant or driver",key="ledger_payment_search")
        with y:minimum=st.number_input("Minimum payment (₹)",min_value=0.0,value=0.0,step=500.0,key="ledger_pay_min")
    if method!="All":p=p[p.method.eq(method)]
    if kind!="All":p=p[p.payment_type.eq(kind)]
    if cat!="All":p=p[p.category.eq(cat)]
    p=li.transaction_search(p[p.amount.ge(minimum)],q,["reference","related_item","trip_id","merchant","driver","plate"])
    summary=li.payment_summary(p)
    metric_row([("Money released",money(summary["total"]),f"{summary['count']} simulated settled payments"),("Paid to merchants",money(summary["direct"]),"Direct payment"),("Trip wallet top-ups",money(summary["wallet"]),"Funding, not yet necessarily spent"),("Driver reimbursements",money(summary["reimbursed"]),"Repaid driver's personal spend")])
    if p.empty:st.info("No payments match the selected filters.");return
    settled=p[p.status.eq(li.SETTLED)]
    if not settled.empty:
        a,b=st.columns([1,1])
        with a,st.container(border=True):
            section("Where funds went","Payment purpose")
            ledger_breakdown(settled,"payment_type","Purpose","payment_purpose")
        with b,st.container(border=True):
            section("Vehicles receiving most funds","Top 8 by simulated payments")
            ledger_breakdown(settled,"plate","Vehicle","payment_vehicle")
    st.caption(f"{len(p):,} payment records. Direct merchant payment creates a booked expense as well; a wallet top-up does not. Reimbursements repay earlier self-funded expenses. Do not add payments to expenses to calculate cost.")
    fields=["reference","related_item","trip_id","driver","plate","payment_type","method","category","merchant","amount","status","created_at"]
    table(p,fields,["amount"],key="ledger_pay_table")
    download(p[fields],"Export filtered payment ledger","payment_csv")
    payment_labels={r.event_id:f"{r.reference or r.event_id} · {money(r.amount)} · {r.payment_type}" for r in p.itertuples()}
    event=st.selectbox("Inspect payment / funding record",p.event_id.tolist(),format_func=lambda x:payment_labels.get(x,str(x)),key="ledger_payment_detail")
    rec=p.set_index("event_id").loc[event]
    with st.container(border=True):
        section("Payment details",f"{rec.payment_type} · {rec.status}")
        evidence_fields({"reference":rec.reference or "Not recorded","related_request_or_expense":rec.related_item,"trip":rec.trip_id,"vehicle":rec.plate,"driver":rec.driver,"category":rec.category,"merchant":rec.merchant,"amount_released":fullmoney(rec.amount),"original_request_or_claim":fullmoney(rec.requested_amount) if pd.notna(rec.requested_amount) else "Not recorded","method":rec.method,"recorded_date":rec.created_at or "Not recorded"})
        st.markdown(f"**Reason:** {esc(rec.reason) if pd.notna(rec.reason) and rec.reason else 'Not recorded'}")
        st.markdown(f"**Review note:** {esc(rec.review_note) if pd.notna(rec.review_note) and rec.review_note else 'Not recorded'}")
        if rec.payment_type=="Driver reimbursement":
            linked=expenses[expenses.id.eq(rec.related_item)]
        else:
            linked=expenses[expenses.trip_id.eq(rec.trip_id)&expenses.reference.eq(rec.reference)] if rec.reference else expenses.iloc[0:0]
        if linked.empty:st.info("No expense shares this payment reference. A top-up may be spent later through separately booked expenses; it is not an expense on its own.")
        else:
            section("Recorded expense link","Exact transaction reference or reimbursed expense ID only; not a complete tracing of wallet spending.")
            table(linked,["id","category","merchant","source","amount","expense_date"],["amount"],key="ledger_linked_expense")

def expense_ledger(scoped,start,end):
    section("Expense ledger — what the trip actually cost","Shows booked expenses regardless of how they were funded. A self-funded expense is recorded once; reimbursement is a separate payment, not a second expense.")
    e=li.date_scope(expenses[expenses.trip_id.isin(scoped.id)],"expense_date",start,end)
    with st.container(border=True,key="expense_filters"):
        c1,c2,c3=st.columns(3)
        with c1:cat=st.selectbox("Expense category",["All"]+db.CATEGORIES,key="expense_filter")
        with c2:source=st.selectbox("Funding source",["All"]+sorted(expenses.source.dropna().unique().tolist()),key="ledger_expense_source")
        with c3:rb=st.selectbox("Reimbursement status",["All","Not applicable","Pending","Held","Approved","Rejected"],key="ledger_expense_rb")
        c4,c5,c6=st.columns([1,1.6,1])
        with c4:
            merchant=st.selectbox("Merchant",["All"]+sorted(e.merchant.dropna().unique().tolist()),key="ledger_merchant")
        with c5:q=st.text_input("Find an expense",placeholder="Expense ID, invoice, reference, trip or driver",key="ledger_expense_search")
        with c6:mn=st.number_input("Minimum expense (₹)",min_value=0.0,value=0.0,step=500.0,key="ledger_expense_min")
    for col,value in [("category",cat),("source",source),("reimbursement_status",rb),("merchant",merchant)]:
        if value!="All":e=e[e[col].eq(value)]
    e=li.transaction_search(e[e.amount.ge(mn)],q,["id","invoice","reference","trip_id","driver","merchant","plate"])
    s=li.expense_summary(e)
    metric_row([("Recorded trip cost",money(s["total"]),f"{s['count']:,} expenses"),("Company-funded spend",money(s["wallet"]),"Consumes trip funds"),("Driver-paid expenses",money(s["self_funded"]),"Included in recorded cost"),("Awaiting reimbursement",money(s["open_reimbursement"]),"Pending / held claims")])
    if e.empty:st.info("No expenses match these filters.");return
    a,b=st.columns(2)
    with a,st.container(border=True):
        section("Largest spending categories","Find what is driving your operating costs.")
        ledger_breakdown(e,"category","Category","expense_category")
    with b,st.container(border=True):
        section("Vehicles with highest expenses","Top 8 vehicles in this selection.")
        ledger_breakdown(e,"plate","Vehicle","expense_vehicle")
    totals=e.groupby("category").amount.sum().sort_values(ascending=False)
    if s["total"]>0:st.info(f"**{totals.index[0]}** is the largest expense category: **{money(totals.iloc[0])} ({totals.iloc[0]/s['total']:.0%})** of selected cost. Approved self-funded reimbursements: **{money(s['approved_reimbursement'])}**; already included in booked cost.")
    fields=["id","trip_id","driver","plate","route","expense_date","category","merchant","amount","source","reimbursement_status","proof_count","reference","invoice"]
    table(e,fields,["amount"],key="ledger_expense_table")
    download(e[fields],"Export filtered expense ledger","expenses_csv")
    expense_labels={r.id:f"{r.id} · {r.category} · {money(r.amount)}" for r in e.itertuples()}
    eid=st.selectbox("Inspect an expense",e.id.tolist(),format_func=lambda x:expense_labels.get(x,str(x)),key="ledger_expense_detail")
    er=e.set_index("id").loc[eid]
    with st.container(border=True):
        section("Expense details",f"{eid} · {er.category} · {er.source}")
        evidence_fields({"trip":er.trip_id,"vehicle":er.plate,"driver":er.driver,"merchant":er.merchant,"amount":er.amount,"invoice":er.invoice,"reference":er.reference,"reimbursement_status":er.reimbursement_status,"expense_date":er.expense_date})
        if er.note:st.markdown(f"**Expense description:** {esc(er.note)}")
        st.caption("Supporting files are available below when uploaded.")
        display_documents("expense",eid,"owner_ledger_expense")

def reconciliation_ledger(scoped,all_payments):
    section("Trip reconciliation — settle the trip record","Full-lifetime trip balances. Date and transaction-level filters deliberately do not reduce these totals. Closure is blocked until open emergency funding and self-funded claims are resolved.")
    t=li.reconciliation(scoped,requests,reimbursements)
    metric_row([("Active trips",int(t.status.eq("Active").sum()),"In selected scope"),("Ready to close",int(t.readiness.eq("Ready to close").sum()),"No open requests or claims"),("Action required",int(t.readiness.eq("Action required").sum()),"Resolve pending or held requests"),("Active wallet balance",money(t.loc[t.status.eq("Active"),"balance"].sum()),"Unused allocation; not a real bank balance")])
    with st.container(border=True,key="reconciliation_filters"):
        choice=st.selectbox("Reconciliation status",["All","Ready to close","Action required","Completed"],key="ledger_close_status")
    shown=t if choice=="All" else t[t.readiness.eq(choice)]
    if shown.empty:st.info("No trips match this reconciliation filter.");return
    # Active trips appear first and ready-to-close trips are easy to find.
    shown=shown.assign(_active=shown.status.eq("Active")).sort_values(["_active","start_date"],ascending=False).drop(columns="_active")
    cols=["id","plate","driver","status","readiness","budget","emergency_funding","total_funds","wallet_spent","self_funded","balance","open_requests","open_claims"]
    table(shown,cols,["budget","emergency_funding","total_funds","wallet_spent","self_funded","balance"],key="ledger_reconcile_table")
    download(shown[cols],"Export filtered reconciliation","ledger_reconciliation_csv")
    reconcile_labels={r.id:f"{r.id} · {tmap[r.id]} · {r.readiness}" for r in shown.itertuples()}
    with st.container(border=True,key="reconciliation_trip_filter"):
        tid=st.selectbox("Trip to reconcile and close",shown.id.tolist(),format_func=lambda x:reconcile_labels.get(x,str(x)),key="reconcile")
    row=shown.set_index("id").loc[tid]
    te=expenses[expenses.trip_id.eq(tid)];tp=all_payments[all_payments.trip_id.eq(tid)];tr=requests[requests.trip_id.eq(tid)];rb=reimbursements[reimbursements.trip_id.eq(tid)]
    with st.container(border=True,key="selected_trip_reconciliation"):
        section("Selected trip settlement",f"{tid} · {row.readiness}")
        evidence_fields({"vehicle":row.plate,"driver":row.driver,"route":f"{row.origin} → {row.destination}","distance_km":row.km,"trip_start":row.start_date,"trip_status":row.status})
        metric_row([("Initial allocation",money(row.budget),"Original trip budget"),("Emergency funding",money(row.emergency_funding),"Additional settled funds"),("Total allocated funds",money(row.total_funds),"Initial + emergency"),("Company-funded expenses",money(row.wallet_spent),"Spend from allocated funds"),("Residual wallet balance",money(row.balance),"Total funds − company-funded spend")])
        metric_row([("Total trip cost",money(row.spent),"Wallet + self-funded expenses"),("Driver paid personally",money(row.self_funded),"Part of trip cost"),("Reimbursed",money(row.reimbursed),"Already paid to driver"),("Awaiting reimbursement",money(row.pending_reimbursement),"Open self-funded claims")])
        st.markdown(f'<div class="settlement-equation"><div><span>Allocated funds</span><b>{esc(money(row.total_funds))}</b></div><strong>−</strong><div><span>Company-funded spend</span><b>{esc(money(row.wallet_spent))}</b></div><strong>=</strong><div class="settlement-result"><span>Residual balance</span><b>{esc(money(row.balance))}</b></div></div>',unsafe_allow_html=True)
        st.caption("Self-funded expenses do not consume the allocated wallet. Reimbursements do not add to the expense total a second time.")
        if row.balance<-.005:st.warning("Recorded wallet balance is negative. Review historical funding and expenses before treating this as settled.")
        elif row.balance>.005:st.info(f"Unused trip allocation: {money(row.balance)}. Closing records the trip as completed; it does not refund or transfer this amount.")
        else:st.success("No material residual wallet balance.")
        if not te.empty:
            section("Trip cost by category")
            ledger_breakdown(te,"category","Category","reconcile_category")
        section("Closure checklist","Resolve all pending or held items in Approvals before closing an active trip.")
        if row.open_requests:
            st.warning(f"**{row.open_requests} pending / held emergency requests** · {money(row.open_request_amount)} requested")
            table(tr[tr.status.isin(li.OPEN)],["id","category","amount","risk","status","reason"],["amount"],key="reconcile_open_requests")
        else:st.success("No unresolved emergency requests.")
        if row.open_claims:
            st.warning(f"**{row.open_claims} pending / held self-funded claims** · {money(row.open_claim_amount)}")
            table(rb[rb.status.isin(li.OPEN)],["expense_id","category","amount","status","note"],["amount"],key="reconcile_open_claims")
        else:st.success("No unresolved self-funded claims.")
        with st.expander("All recorded payments, expenses and decisions for this trip"):
            section("Payment history")
            table(tp,["reference","payment_type","method","amount","created_at","status"],["amount"],key="trip_payment_history")
            section("Expense history")
            table(te,["id","expense_date","category","merchant","source","amount","reimbursement_status"],["amount"],key="trip_expense_history")
            section("Emergency requests")
            table(tr,["id","category","amount","status","approved_amount","review_note"],["amount","approved_amount"],key="trip_request_history")
            section("Self-funded claims")
            table(rb,["expense_id","amount","status","reference","review_note"],["amount"],key="trip_claim_history")
        if row.status=="Active":
            if st.button("Close trip",type="primary",disabled=row.open_requests+row.open_claims>0,key="close"):
                handle(lambda:db.close_trip(tid,owner_id=owner_id,actor=account["username"]),"Trip reconciled")
        else:st.info("This trip is already completed. Its records are retained for reference.")

def audit_ledger(scoped,start,end,restricted):
    section("Audit trail — who did what, and when","An operational activity log, not a payment or expense ledger. Use it to trace submissions, approval/hold/rejection decisions, recorded expenses, reimbursement reviews, trip allocation and closure.")
    a=db.query("SELECT * FROM audit WHERE owner_id=? ORDER BY created_at DESC",(owner_id,))
    # Only owner-scoped business records; never fetch password hashes, other
    # companies' records, or lender-only information for this display.
    applications=db.query("SELECT id,product,amount,status FROM applications WHERE owner_id=?",(owner_id,))
    account_records=db.query("SELECT username,display_name,role,driver_id FROM accounts WHERE owner_id=?",(owner_id,))
    a=li.audit_events(a,trips,requests,expenses,payments,drivers,reimbursements=reimbursements,applications=applications,accounts=account_records)
    if restricted:a=a[a.trip_id.isin(scoped.id)]
    a=li.date_scope(a,"created_at",start,end)
    with st.container(border=True,key="audit_filters"):
        c1,c2,c3=st.columns(3)
        with c1:kind=st.selectbox("Event type",["All"]+sorted(a.event_type.dropna().unique().tolist()),key="ledger_audit_kind")
        with c2:actor=st.selectbox("Performed by",["All"]+sorted(a.performed_by.dropna().unique().tolist()),key="ledger_audit_actor")
        with c3:q=st.text_input("Search activity",placeholder="Record, ID, driver, route, actor or activity",key="ledger_audit_search")
    if kind!="All":a=a[a.event_type.eq(kind)]
    if actor!="All":a=a[a.performed_by.eq(actor)]
    a=li.transaction_search(a,q,["action","item","detail","related_record","related_reference","record_type","link_status","trip_id","vehicle","driver","route","related_party","actor","performed_by","payment_reference"])
    metric_row([("Recorded events",len(a),"Matching activity"),("Emergency decisions",int(a.action.isin(["Approved","Rejected","Held"]).sum()),"Approval / hold / reject"),("Reimbursement reviews",int(a.action.str.startswith("Reimbursement").sum()),"Recorded claim decisions"),("Trips closed",int(a.action.eq("Trip reconciled").sum()),"Recorded close actions")])
    st.caption("Pre-generated historical records do not have a full replayed audit history. Older rows may record a role or driver ID rather than a user login. Company-level events without a linked trip appear when all trip filters are cleared. Lending cases have their own activity trail in Enquiry pipeline.")
    if a.empty:st.info("No recorded audit events match the filters. Submit or review a request, record an expense, or close a trip to generate new activity.");return
    fields=["created_at","performed_by","action","related_record","related_reference","trip_id","vehicle","link_status","activity_detail"]
    table(a,fields,key="ledger_audit_table")
    # Export the original identifiers, event note and original actor as well
    # as the resolved current context, without altering the stored audit row.
    export_fields=["id","owner_id","created_at","actor","performed_by","action","event_type","item","detail",
                   "related_record","record_type","related_reference","link_status","trip_id","vehicle","driver",
                   "route","related_party","amount_label","linked_amount","current_status","funding_source","payment_reference","activity_detail"]
    download(a[export_fields],"Export filtered audit history","audit_csv")
    audit_labels={r.id:f"{r.created_at} · {r.action} · {r.related_record}"+(f" · {r.related_reference}" if r.related_reference else "") for r in a.itertuples()}
    aid=st.selectbox("Inspect an audit event",a.id.tolist(),format_func=lambda x:audit_labels.get(x,str(x)),key="ledger_audit_detail")
    ev=a.set_index("id").loc[aid]
    with st.container(border=True,key="audit_activity_record"):
        section("Activity record",ev.action)
        st.markdown(f'<div class="audit-related-record"><small>Related record</small><strong>{esc(ev.related_record)}</strong><span>{esc(ev.link_status)}</span></div>',unsafe_allow_html=True)
        evidence_fields({"recorded_at":ev.created_at,"performed_by":ev.performed_by,"event_type":ev.event_type})
        st.markdown(f'<div class="audit-event-note"><b>What happened</b><div>{esc(ev.activity_detail or "No detail was recorded.")}</div></div>',unsafe_allow_html=True)
        if ev.link_status=="Workspace event":
            st.info("This is a workspace setup event. No individual trip, expense or payment is associated with it.")
        elif ev.link_status=="Reference unavailable":
            st.warning("The original audit reference could not be linked to an available record in this business. The event is preserved; no related details have been assumed.")
        else:
            section("Related record details","Current details of the linked business record, which may have changed since the recorded activity.")
            context={"record_type":ev.record_type,"record_reference":ev.related_reference}
            if pd.notna(ev.linked_amount) and ev.amount_label:
                context[ev.amount_label.replace(" ","_").lower()]=fullmoney(ev.linked_amount)
            if ev.current_status:context["current_status"]=ev.current_status
            if ev.related_party:context["merchant"]=ev.related_party
            if ev.funding_source:context["funding_or_payment_method"]=ev.funding_source
            if ev.payment_reference:context["recorded_reference_(simulated)"]=ev.payment_reference
            if ev.trip_id:
                context.update(trip=ev.trip_id,vehicle=ev.vehicle,driver=ev.driver,route=ev.route)
            else:
                context["trip"]="Not applicable — business-level record"
            evidence_fields(context)
        with st.expander("Original audit reference & technical details",expanded=False):
            evidence_fields({"audit_event_id":aid,"original_related_item":ev["item"],"original_actor":ev.actor,"original_action":ev.action})
            st.text(str(ev["detail"]) if pd.notna(ev["detail"]) and str(ev["detail"]).strip() else "No original detail recorded.")

def ledger():
    page_heading("Ledger & reconciliation","Understand money released, expenses incurred, trip settlement and operational accountability.")
    scoped,start,end,restricted=ledger_filters()
    all_payments=li.payment_events(payments,requests,reimbursements,expenses)
    with st.container(key="ledger_workstreams"):
        pt,et,rt,at=st.tabs(["Payment ledger","Expense ledger","Trip reconciliation","Audit trail"])
        with pt:payment_ledger(scoped,start,end,all_payments)
        with et:expense_ledger(scoped,start,end)
        with rt:reconciliation_ledger(scoped,all_payments)
        with at:audit_ledger(scoped,start,end,restricted)

def manage_team():
    page_heading("Team accounts","Create sign-in credentials for drivers in your transport business.")
    st.caption("These accounts are stored locally. Driver accounts see only the linked driver's trips. Share passwords privately; demo credentials on the login page are public test accounts only.")
    with st.container(border=True):
        selected=st.selectbox("Link to existing driver",drivers.id.tolist(),format_func=lambda x:f"{drivers.set_index('id').loc[x,'name']} · {x}",key="team_driver")
        team_name=drivers.set_index("id").loc[selected,"name"]
        with st.form("team_account_form"):
            username=st.text_input("Username",key="team_user")
            password=st.text_input("Password (at least 8 characters)",type="password",key="team_password")
            confirm=st.text_input("Confirm password",type="password",key="team_confirm")
            submit=st.form_submit_button("Create team account",type="primary")
        if submit:
            if password!=confirm:st.error("Passwords do not match.")
            else:handle(lambda:auth.create_team_account(account["username"],username,password,team_name,"Driver",selected),"Driver account created")
    section("Created driver accounts","Passwords are never displayed or exported.")
    accounts=auth.team_accounts(account["username"])
    if accounts.empty:st.info("No custom accounts created yet.")
    else:table(accounts)

with phase1, st.container(key="expense_workspace"):
    if role=="Driver":driver_home()
    else:
        tabs=st.tabs(["Overview","Trips & budgets","Approvals","Ledger & reconciliation","Team accounts"])
        with tabs[0]:overview()
        with tabs[1]:manage_trips()
        with tabs[2]:approvals_workspace()
        with tabs[3]:ledger()
        with tabs[4]:manage_team()

def financial_overview(trips,expenses,requests,scope_mode):
    page_heading("Financial analytics","Understand spending, trip budgets and running costs for your current selection.")
    with st.container(border=True,key="reporting_filters"):
        period=st.selectbox("Reporting period (trip start date)",["All history","Last 90 days","Last 30 days"],key="period")
    if period!="All history":
        days=90 if period=="Last 90 days" else 30
        trips=trips[pd.to_datetime(trips.start_date)>=pd.Timestamp(date.today())-pd.Timedelta(days=days)]
    ids=set(trips.id)
    e=expenses[expenses.trip_id.isin(ids)]
    r=requests[requests.trip_id.isin(ids)]
    completed=trips[trips.status=="Completed"]
    cost_km=completed.spent.sum()/completed.km.sum() if completed.km.sum()>0 else None
    over=trips[trips.spent>trips.budget+trips.emergency_funding]
    metric_row([("Recorded expenses",money(e.amount.sum()),None),("Completed-trip cost/km",f"₹{cost_km:.2f}" if cost_km is not None else "—","Completed trips only"),("Over-budget trips",len(over),None),("High-risk claims",(r.risk>=60).sum(),"Emergency requests")])
    st.caption("All figures and exports on this tab use the selected vehicles or drivers and trip-start reporting period. Other intelligence tabs use the full history of your transport business and their own controls.")
    if trips.empty:
        st.info("No trips match this vehicle or driver and reporting period. Choose another period or change the Financial Analytics filter.")
        return
    if scope_mode in ("Fleet details","Driver details"):
        is_vehicle=scope_mode=="Fleet details"
        section("Vehicle spending details" if is_vehicle else "Driver spending details","Compare results for the selected vehicles or drivers with recorded trips.")
        summary=ai.entity_spend_summary(trips,r,scope_mode)
        entity,label=("vehicle_id","plate") if is_vehicle else ("driver_id","driver")
        display=summary[[entity,label,"trips","active_trips","total_spent","cost_per_km","over_budget_trips","high_risk_requests"]].rename(columns={
            entity:"Vehicle ID" if is_vehicle else "Driver ID",label:"Vehicle registration" if is_vehicle else "Driver name",
            "trips":"Trips","active_trips":"Active trips","total_spent":"Recorded expenses",
            "cost_per_km":"Completed-trip cost/km","over_budget_trips":"Over-budget trips","high_risk_requests":"High-risk requests"})
        table(display,moneycols=["Recorded expenses","Completed-trip cost/km"],key="intelligence_entity_summary")
        download(display,"Export "+("vehicle" if is_vehicle else "driver")+" details","intelligence_entities_csv")
    a,b=st.columns([1.25,1])
    with a,st.container(border=True):
        section("Budget versus actual","Total funding and expenses by trip-start month")
        m=trips.assign(month=pd.to_datetime(trips.start_date).dt.to_period("M").astype(str),funded=trips.budget+trips.emergency_funding).groupby("month",as_index=False)[["budget","funded","spent"]].sum()
        fig=go.Figure([go.Bar(x=m.month,y=m.funded,name="Total funded",marker_color="#b9d3df"),go.Bar(x=m.month,y=m.spent,name="Recorded expense",marker_color=TEAL),go.Scatter(x=m.month,y=m.budget,mode="lines+markers",name="Initial budget",line=dict(color=GOLD,width=2))]);fig.update_layout(barmode="group",yaxis_tickprefix="₹");plot(fig,335)
    with b,st.container(border=True):
        section("Where your money goes","Spending by expense type")
        if e.empty:st.info("No expenses booked on these trips.")
        else:
            cat=e.groupby("category",as_index=False).amount.sum().sort_values("amount")
            fig=px.bar(cat,x="amount",y="category",orientation="h",color_discrete_sequence=[TEAL]);fig.update_xaxes(tickprefix="₹");plot(fig,335)
    if completed.empty or cost_km is None or cost_km<=0:
        st.info("Completed-trip cost comparisons will appear once there is completed trip history with recorded spend.")
        return
    a,b=st.columns(2)
    with a,st.container(border=True):
        section("Highest cost routes","Completed trips only; ₹ per kilometre")
        rt=completed.assign(route=completed.origin+" → "+completed.destination).groupby("route",as_index=False).agg(spent=("spent","sum"),km=("km","sum"),trips=("id","count"))
        rt["cost_per_km"]=rt.spent/rt.km
        rt=rt.sort_values("cost_per_km")
        fig=px.bar(rt,x="cost_per_km",y="route",orientation="h",color_discrete_sequence=[BLUE]);fig.update_xaxes(tickprefix="₹");plot(fig,350)
    with b,st.container(border=True):
        section("Vehicle efficiency","Completed-trip spend per km by vehicle class")
        vt=completed.groupby("kind",as_index=False).agg(spend=("spent","sum"),km=("km","sum"))
        vt["cost_per_km"]=vt.spend/vt.km
        plot(px.bar(vt,x="kind",y="cost_per_km",color="kind",color_discrete_sequence=PALETTE).update_layout(showlegend=False),350)
    section("Routes worth reviewing","Compare route expense per kilometre with this selection's average. Differences are not guaranteed savings.")
    rt["fleet_avg"]=cost_km;rt["variance_pct"]=(rt.cost_per_km/cost_km-1)*100
    rt["potential_savings"]=np.maximum(0,(rt.cost_per_km-cost_km)*rt.km)
    table(rt.sort_values("variance_pct",ascending=False),["route","trips","km","cost_per_km","fleet_avg","variance_pct","potential_savings"],["cost_per_km","fleet_avg","potential_savings"])
    download(rt,"Export route cost analysis","route_csv")

def fraud(trips,expenses,requests,reference_trips,reference_expenses):
    page_heading("Expense checks & unusual spending","Find requests that need a closer look. A warning does not mean the driver or merchant committed fraud.")
    r=requests.assign(risk_band=requests.risk.map(risk_level))
    high=r[r.risk>=60];openhigh=high[high.status.isin(["Pending","Held"])]
    metric_row([("Flagged high risk",len(high),"All emergency requests"),("High-risk exposure",money(high.amount.sum()),"Amount requested, not a proven loss"),("Open flagged requests",len(openhigh),"Review before paying"),("High-risk share",f"{len(high)/max(len(r),1):.1%}","Share of emergency requests")])
    with st.container(border=True):
        section("Which emergency requests should I check?")
        st.markdown('<div class="risk-explain"><div class="risk-low"><b>0–24 · Low concern</b><span>Routine review</span></div><div class="risk-mid"><b>25–59 · Needs checking</b><span>Ask for missing details</span></div><div class="risk-high"><b>60–100 · High concern</b><span>Review proof before paying</span></div></div>',unsafe_allow_html=True)
        with st.container(border=True,key="risk_filters"):
            c1,c2=st.columns([1,1])
            threshold=c1.slider("Minimum risk score to show",0,100,60,key="fraud_threshold",help="This is your chosen filter, not a calculated score. 60 shows requests scored 60 or higher; reducing it shows more requests.")
            status=c2.selectbox("Request status",["All","Pending","Held","Approved","Rejected"],key="fraud_status")
        f=r[r.risk>=threshold];f=f if status=="All" else f[f.status==status]
        st.caption(f"{len(f)} requests at or above {threshold}/100. Lower the minimum to see more requests; it does not change any score.")
        table(f.sort_values(["risk","amount"],ascending=False),["id","driver","plate","merchant","amount","risk","risk_band","status"],["amount"])
        download(f,"Export requests to check","flagged_csv")
        if not f.empty:
            rid=st.selectbox("See why a request was flagged",f.sort_values(["risk","amount"],ascending=False).id.tolist(),key="risk_detail")
            request=f.set_index("id").loc[rid]
            section(f"Risk score: {int(request.risk)}/100",f"{request.driver} · {request.merchant} · {fullmoney(request.amount)}")
            findings_panel(json.loads(request.findings))
        with st.expander("How is the risk score calculated?"):
            st.markdown("**Risk score = total warning points, capped at 100.** Higher means more checks are needed. This is a rule-based score, not a probability of fraud. The minimum-risk slider above is simply the cutoff you choose.")
            rules=pd.DataFrame([
                ("Same invoice or exact same receipt already used","50"),
                ("Amount differs from document / no amount extracted","25 / 15"),
                ("Merchant details marked for checking","15"),
                ("Merchant name differs / not extracted","12 / 5"),
                ("Reported location differs / missing","10 / 5"),
                ("QR ID mismatch / missing","20 / 8"),
                ("QR entered manually","5"),
                ("Vehicle does not match / missing","12 / 5"),
                ("Expense above category cost benchmark","8 or 15"),
                ("Two or more open requests on trip","10"),
                ("Evidence manual or synthetic, not local OCR","8"),
            ],columns=["Warning sign","Points added"])
            table(rules)
            st.info("Example: repeated evidence (50) + amount mismatch (25) + merchant details marked for checking (15) = 90/100 before any other warning points. Historical scores are pre-generated; new requests use these checks.")
    with st.container(border=True):
        section("Repeated driver & merchant requests","See if a driver frequently asks for emergency money at the same fuel station, garage or other merchant.")
        pairs=ai.driver_merchant_signals(r)
        st.caption("Example: if a driver makes 5 emergency requests and 4 are from one garage, 80% of that driver’s requests with a named merchant came from that garage. This could be a regular service location, not wrongdoing.")
        if pairs.empty:st.info("No driver–merchant pair has two or more emergency requests yet. The list will appear when repeat requests are recorded.")
        else:
            view=pairs[["driver","merchant","requests","driver_total","share_pct","total_claims","high_claims","action"]].rename(columns={"requests":"Times requested","driver_total":"Driver's total requests","share_pct":"Share (%)","total_claims":"Total requested (₹)","high_claims":"High-risk requests","action":"What to check"})
            table(view.head(30),moneycols=["Total requested (₹)"])
            download(pairs,"Export repeat request details","driver_merchant_csv")
        st.caption("Counts include all request statuses for named merchants, not actual payments. Merchant NA is excluded. Exact driver and merchant IDs are used to avoid confusing people with the same name.")
        with st.expander("See merchants a driver uses regularly (recorded expenses)",expanded=pairs.empty):
            visits=ai.driver_merchant_visits(expenses)
            st.caption("This is separate from emergency requests. It shows merchants where a driver has booked expenses on at least two different trips. A regular fuel station may be completely normal.")
            if visits.empty:st.info("No repeat merchant usage across different trips.")
            else:
                table(visits[["driver","merchant","trips","expenses_booked","total_spent","share_pct"]].head(30).rename(columns={"trips":"Different trips","expenses_booked":"Expenses booked","total_spent":"Total spent","share_pct":"Share of driver spend (%)"}),moneycols=["Total spent"])
                st.caption("Share is the percentage of the driver's recorded spend at named merchants, not all trip spending. Ask why the merchant is used frequently only if the pattern is unexpected.")

    with st.container(border=True):
        section("Expenses that cost more than usual","Compare the recorded amount with the high end of past expenses in the same category.")
        out,stats=ai.expense_outliers(expenses,trips,reference_expenses=reference_expenses,reference_trips=reference_trips)
        cat=st.selectbox("Expense type",["All categories"]+db.CATEGORIES,key="outlier_category")
        view=out if cat=="All categories" else out[out.category==cat]
        metric_row([("Expenses to check",len(view),"Above the historical high-end amount"),("Amount above usual",money(view.extra_amount.sum()),"Difference, not confirmed savings")])
        st.caption("Usual high-end amount: roughly 95 out of every 100 past completed-trip expenses in that category across your transport business were at or below this amount. The benchmark uses business-wide history (at least 20 past expenses per category); the list below shows expenses across your transport business, with the expense-type filter applied. Long journeys, higher prices or major repairs can legitimately cost more.")
        if view.empty:st.info("No high-cost expenses found for this selection, or there is not enough past data.")
        else:
            top=view.iloc[0]
            st.markdown(f'<div class="plain-example"><div><small>Example from your records · {esc(top.category)}</small><b>{esc(fullmoney(top.amount))} recorded</b></div><div><small>Usual high-end</small><b>{esc(fullmoney(top.usual_high))}</b></div><div class="extra-cost"><small>Amount above usual</small><b>+{esc(fullmoney(top.extra_amount))}</b></div></div>',unsafe_allow_html=True)
            display=view[["id","expense_date","driver","merchant","category","amount","usual_high","extra_amount","action"]].rename(columns={"id":"Expense ID","expense_date":"Date","category":"Expense type","amount":"Paid amount","usual_high":"Usual high-end","extra_amount":"Extra amount","action":"Suggested check"})
            table(display.head(100),moneycols=["Paid amount","Usual high-end","Extra amount"])
            download(display,"Export expenses to check","expensive_expenses_csv")
            selected=st.selectbox("Inspect an expense",view.head(100).id.tolist(),format_func=lambda x:f"{x} · {view.set_index('id').loc[x,'driver']} · {fullmoney(view.set_index('id').loc[x,'amount'])}",key="outlier_detail")
            item=view.set_index("id").loc[selected]
            st.write(f"**{item.driver}** recorded a {item.category.lower()} expense of **{fullmoney(item.amount)}** at {item.merchant}. This is **{fullmoney(item.extra_amount)} above** the past high-end amount of {fullmoney(item.usual_high)}. Check the bill, route, quantity and reason with the driver before deciding.")
            if item.proof_count:display_documents("expense",selected,"outlier_check")
            else:st.caption("No additional proof files attached to this expense.")
        with st.expander("View past expense reference amounts"):
            summary=stats.rename(columns={"category":"Expense type","history_count":"Past expenses","typical":"Typical amount (middle value)","usual_high":"Usual high-end"})
            table(summary,moneycols=["Typical amount (middle value)","Usual high-end"])
            st.caption("This is an internal historical benchmark, not a market price or automatic rejection rule.")

def predictive_budget(trips,scope_label,scope_key,selected_vehicle=None):
    page_heading("Plan the next trip budget","Estimate how much to allocate, then compare with what similar completed trips cost.")
    h=trips[trips.status.eq("Completed")]
    # Default to a frequently used route for the currently selected history.
    route_options=list(db.ROUTES)
    if not h.empty:
        pairs=h.groupby(["origin","destination"]).size()
        route_index=max(range(len(route_options)),key=lambda i:int(pairs.get(tuple(route_options[i][:2]),0)))
    else:route_index=0
    a,b=st.columns([1,1.2])
    with a,st.container(border=True):
        route=st.selectbox("Route preset",route_options,index=route_index,format_func=lambda x:f"{x[0]} → {x[1]} ({x[2]} km)",key="route_"+scope_key)
        distance=st.number_input("Distance (km)",min_value=1,max_value=6000,value=route[2],step=50,key="dist_"+scope_key+"_"+str(route[2]))
        default_mileage=float(selected_vehicle["mileage"]) if selected_vehicle is not None else float(h.mileage.median()) if not h.empty else 4.8
        default_mileage=round(max(1.0,min(15.0,default_mileage)),1)
        mileage=st.number_input("Vehicle mileage (km/L)",min_value=1.0,max_value=15.0,value=default_mileage,step=.2,key="mileage_"+scope_key)
        diesel=st.number_input("Diesel cost (₹/L)",min_value=40.0,max_value=200.0,value=95.0,step=1.0,key="diesel_"+scope_key)
        toll=st.number_input("Estimated tolls (₹)",min_value=0.0,value=float(distance*3.2),step=100.0,key="toll_"+scope_key+"_"+str(distance))
        days=st.number_input("Trip duration (days)",min_value=1,max_value=30,value=max(1,min(30,math.ceil(distance/450))),key="days_"+scope_key+"_"+str(distance))
        default_age=int(selected_vehicle["age"]) if selected_vehicle is not None else 6
        age=st.slider("Vehicle age (years)",0,20,max(0,min(20,default_age)),key="vehicle_age_"+scope_key)
        st.caption("Defaults are planning assumptions. Enter current fuel, toll, mileage and route details.")
    breakdown=ai.predict_budget(distance,mileage,diesel,toll,days,age)
    total=sum(breakdown.values())
    with b,st.container(border=True):
        metric_row([("Recommended trip budget",money(total),"Includes 10% reserve")])
        st.caption("The estimate adds your fuel, tolls, allowance and maintenance costs, plus a 10% reserve for surprises.")
        frame=pd.DataFrame({"category":list(breakdown.keys()),"amount":list(breakdown.values())})
        plot(px.bar(frame.sort_values("amount"),x="amount",y="category",orientation="h",color_discrete_sequence=[TEAL]).update_xaxes(tickprefix="₹"),285)
        table(frame,moneycols=["amount"])
    history=ai.comparable_trip_history(trips,route[0],route[1],distance,total)
    with st.container(border=True,key="past_trip_insights"):
        section("What did similar past trips cost?",f"{scope_label} · Completed trips near the planned distance (within 20%)")
        if history["count"]==0:
            st.info("No comparable completed trips in your transport business history. Use the budget estimate above and check actual rates; RaahiFin will learn from more recorded trips.")
            return
        sample=history["trips"]; count=history["count"]
        st.caption(f"Comparing {count} completed {'trip' if count==1 else 'trips'} · {history['match']}. Recorded expenses are illustrative, not today’s market prices.")
        if history["enough"]:
            typical=history["typical"];high=history["usual_high"];low=history["usual_low"]
            covered=history["covered"];gap=history["gap"]
            metric_row([("Typical past trip spend",money(typical),"Middle value in past trips"),("Usual spending range",f"{money(low)} – {money(high)}","Middle half of similar trips"),("Comparable trips",count,"Completed trips only")])
            direction="above" if gap>=0 else "below"
            class_name="good" if total>=high else "caution"
            st.markdown(f'<div class="budget-insight {class_name}"><div><span>Planned budget</span><strong>{esc(fullmoney(total))}</strong></div><div><span>Typical past spend</span><strong>{esc(fullmoney(typical))}</strong></div><div><span>Compared with past trips</span><strong>{esc(fullmoney(abs(gap)))} {direction}</strong></div></div>',unsafe_allow_html=True)
            ratio=covered/count
            st.markdown(f'<div class="history-coverage"><div><b>{covered} of {count}</b> similar past trips would fit within your planned budget</div><div class="history-track" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="{ratio*100:.0f}"><span style="width:{ratio*100:.1f}%"></span></div><small>{ratio:.0%} of comparable past trips · This is historical coverage, not a forecast guarantee.</small></div>',unsafe_allow_html=True)
            if total<high:
                st.warning(f"Review the allocation before dispatch: past higher-cost trips reached around {money(high)}. Check fuel, tolls, load, route and repair needs, and keep sufficient emergency funds.")
            else:
                st.success("The budget covers the usual higher end of comparable past trips. Confirm current prices and keep contingency for unexpected repairs.")
        else:
            st.info(f"Only {count} comparable completed {'trip' if count==1 else 'trips'}. Review the actual examples below; RaahiFin needs at least 3 comparable trips before showing a typical range.")
        section("Recent comparable trips","Check how much similar completed trips actually cost.")
        recent=sample.head(8).copy()
        recent["route"]=recent.origin+" → "+recent.destination
        recent["funded"]=recent.budget+recent.emergency_funding
        shown=recent[["id","start_date","plate","driver","route","km","spent","funded"]].rename(columns={"id":"Trip ID","start_date":"Started","plate":"Vehicle","driver":"Driver","route":"Route","km":"Distance (km)","spent":"Actual spend","funded":"Total funding"})
        table(shown,moneycols=["Actual spend","Total funding"],key="comparable_trip_table")
        download(shown,"Export comparable trip examples","comparable_trips_csv")
        st.caption("The comparison uses completed trips across your transport business, prioritizing the same direction and similar distance; when fewer than three match, other similar-distance routes may be used. Different mileage, payloads, fuel prices and repairs can change the next trip's cost.")

def merchant_intelligence(merchants,expenses,requests):
    page_heading("Merchant intelligence · Know where your money goes","Review fuel stations, garages, tyre shops and other merchants used by your transport business.")
    m=ai.merchant_review_summary(merchants,expenses,requests)
    if m.empty:
        st.info("No named merchants have recorded expenses or emergency requests for this selection.")
        return
    total=m.spend.sum()
    needs=m[m.needs_review]
    metric_row([("Merchants",len(m),"Named merchants"),("Total merchant spend",money(total),"Recorded expenses; excludes NA"),("Merchants to review",len(needs),"Directory or request warning"),("Spend at merchants to review",money(needs.spend.sum()),"Recorded spend, not a loss estimate")])
    st.markdown('<div class="merchant-note"><b>What does the directory status mean?</b> “Known in directory” is a pre-assigned directory flag; it does not mean the merchant’s GST, bank account, UPI or identity has been verified. “Details to check” means confirm the merchant information before paying.</div>',unsafe_allow_html=True)
    a,b=st.columns([1,1])
    with a,st.container(border=True):
        section("Where do I spend the most?","Top named merchants by recorded expense")
        chart=m.nlargest(8,"spend").sort_values("spend")
        fig=px.bar(chart,x="spend",y="name",orientation="h",color_discrete_sequence=[TEAL],hover_data={"name":True,"spend":":,.0f"})
        fig.update_xaxes(tickprefix="₹")
        plot(fig,310)
    with b,st.container(border=True):
        section("Which merchants should I check first?","Highest recorded spend among merchants with a warning")
        if needs.empty:
            st.success("No merchant warnings based on the available directory and request information.")
        else:
            chart=needs.nlargest(8,"spend").sort_values("spend")
            fig=px.bar(chart,x="spend",y="name",orientation="h",color_discrete_sequence=[GOLD],hover_data={"action":True,"high_claims":True,"spend":":,.0f"})
            fig.update_xaxes(tickprefix="₹")
            plot(fig,310)
        st.caption("Larger bars help prioritize a review. A high recorded spend or warning is not proof of fraud.")
    with st.container(border=True,key="merchant_filters"):
        filter=st.selectbox("Show merchants",["All","Needs checking","Known in directory","Details to check"],key="merchant_filter")
    view=m if filter=="All" else m[m.needs_review] if filter=="Needs checking" else m[m.verified==(1 if filter=="Known in directory" else 0)]
    view=view.sort_values("spend",ascending=False)
    display=view[["name","city","category","verified","drivers_using","transactions","spend","share_pct","high_claims","action"]].rename(columns={"name":"Merchant","city":"City","category":"Type","drivers_using":"Drivers using","transactions":"Expenses booked","spend":"Total spent","share_pct":"Share of spend (%)","high_claims":"High-risk requests","action":"Suggested action"})
    table(display,moneycols=["Total spent"])
    exported=display.copy()
    exported["verified"]=exported["verified"].map({1:"Known in directory",0:"Details to check"})
    download(exported.rename(columns={"verified":"Directory status"}),"Export merchant details","merchant_csv")
    if not view.empty:
        with st.container(border=True):
            section("Look up a merchant","Select a fuel station or workshop to review its expenses and emergency requests.")
            selected=st.selectbox("Merchant to inspect",view.id.tolist(),format_func=lambda x:f"{view.set_index('id').loc[x,'name']} · {view.set_index('id').loc[x,'city']}",key="merchant_detail")
            mm=view.set_index("id").loc[selected]
            metric_row([("Total spent",money(mm.spend),"Recorded expenses"),("Drivers using",int(mm.drivers_using),"Distinct drivers"),("Average expense",money(mm.avg_amount),"Per recorded expense"),("High-risk requests",int(mm.high_claims),"Not necessarily paid")])
            st.write(f"**Suggested action:** {mm.action}.")
            st.caption(f"Directory status: {'Known in directory' if mm.verified else 'Details to check'} · No real-world verification has been performed.")
            e=expenses[expenses.merchant_id==selected]
            section("Recent recorded expenses")
            table(e.head(10),["expense_date","driver","plate","category","amount","source"],["amount"])
            section("Emergency requests to this merchant")
            r=requests[requests.merchant_id==selected].sort_values(["risk","amount"],ascending=False)
            table(r.head(10),["id","driver","category","amount","status","risk"],["amount"])
    st.caption("Directory flags and historical risk scores are synthetic. The app does not check GST registration, bank account ownership, or live merchant payment history.")

def financial_analytics_workspace():
    with st.container(border=True,key="intelligence_scope"):
        section("Analyze your transport business")
        choice,detail=st.columns([1.1,1])
        with choice:
            scope_mode=st.segmented_control("View financial analytics by",["All","Fleet details","Driver details"],default="All",key="intelligence_scope_mode",width="stretch") or "All"
        vehicle_id=None; selected_driver_id=None
        scope_label="All vehicles and drivers"
        with detail:
            if scope_mode=="Fleet details":
                vlabels={x.id:f"{x.plate} · {x.kind} ({x.id})" for x in vehicles.itertuples()}
                vid=st.selectbox("Select fleet vehicle",["All vehicles"]+vehicles.id.tolist(),format_func=lambda x:vlabels.get(x,x),key="intelligence_vehicle")
                if vid!="All vehicles":
                    vehicle_id=vid;scope_label=f"Vehicle: {vehicles.set_index('id').loc[vid,'plate']}"
                else:scope_label="All fleet vehicles"
            elif scope_mode=="Driver details":
                dlabels={x.id:f"{x.name} · {x.id}" for x in drivers.itertuples()}
                did=st.selectbox("Select driver",["All drivers"]+drivers.id.tolist(),format_func=lambda x:dlabels.get(x,x),key="intelligence_driver")
                if did!="All drivers":
                    selected_driver_id=did;scope_label="Driver: "+dlabels[did]
                else:scope_label="All drivers"
            else:
                st.markdown('<div class="all-scope-label"><span>Selection</span><b>All vehicles and drivers</b></div>',unsafe_allow_html=True)
        it,ie,ir=ai.intelligence_scope(trips,expenses,requests,vehicle_id=vehicle_id,driver_id=selected_driver_id)
        st.markdown(f'<div class="intelligence-context"><strong>{esc(scope_label)}</strong><span>{len(it):,} trips</span><span>{it.vehicle_id.nunique():,} vehicles with trips</span><span>{it.driver_id.nunique():,} drivers with trips</span><span>{int(it.status.eq("Completed").sum()):,} completed trips</span></div>',unsafe_allow_html=True)
        st.caption("Applies only to Financial Analytics and its exports. Fraud & anomalies, Predictive budgeting and Merchant intelligence use your complete transport business history and their own controls.")
    financial_overview(it,ie,ir,scope_mode)

with phase2, st.container(key="intelligence_workspace"):
    if role=="Driver":driver_workspace()
    else:
        t=st.tabs(["Financial analytics","Fraud & anomalies","Predictive budgeting","Merchant intelligence"])
        # Entity/reporting selections are deliberately local to the first tab.
        # The remaining tabs receive the original owner-scoped business records.
        with t[0]:financial_analytics_workspace()
        with t[1]:fraud(trips,expenses,requests,trips,expenses)
        with t[2]:predictive_budget(trips,"All vehicles and drivers","all")
        with t[3]:merchant_intelligence(merchants,expenses,requests)

def credit():
    page_heading("Alternative fleet credit profile","Indicative operational readiness score. Not a bureau score, eligibility decision or lending offer.")
    score,components=ai.credit_profile(trips,requests,expenses)
    a,b=st.columns([1.1,1.4])
    with a:
        # Use an actual HTML number and CSS scale instead of a Plotly gauge in a hidden tab.
        # This remains legible even before a plot has resized to its phase container.
        band="strong" if score>=75 else "review" if score>=50 else "low"
        profile="Strong operating profile" if score>=75 else "Further review recommended"
        marker=max(0,min(100,score))
        st.markdown(f'<div class="credit-score-card {band}"><div class="credit-label">Fleet credit readiness score</div><div class="credit-score-line"><span class="credit-score-number">{esc(score)}</span><span class="credit-score-denom">/ 100</span></div><div class="credit-status"><span class="credit-status-dot"></span>{esc(profile)}</div><div class="credit-scale-wrap"><div class="credit-scale" role="meter" aria-label="Indicative credit readiness score" aria-valuemin="0" aria-valuemax="100" aria-valuenow="{marker}" style="--score:{marker}%"><div class="credit-scale-marker"></div></div><div class="credit-scale-labels"><span>0</span><span>50</span><span>75</span><span>100</span></div></div><div class="credit-note">Indicative credit readiness score · not a lender or bureau credit rating.</div></div>',unsafe_allow_html=True)
    with b,st.container(border=True):
        section("Explainable score components","Contribution to the 100-point operational readiness score")
        caps=[35,30,20,15]
        rows=[]
        for (name,val),cap in zip(components.items(),caps):
            pct=max(0,min(100,100*val/cap))
            rows.append(f'<div class="credit-component"><div class="credit-component-top"><span class="credit-component-name">{esc(name)}</span><span class="credit-component-points"><b>{val:.1f}</b> / {cap}</span></div><div class="credit-component-track" role="progressbar" aria-label="{esc(name)}" aria-valuemin="0" aria-valuemax="{cap}" aria-valuenow="{val:.1f}"><span style="width:{pct:.2f}%"></span></div></div>')
        st.markdown('<div class="credit-components">'+"".join(rows)+'</div>',unsafe_allow_html=True)
        st.caption("Historical trip budget adherence, claim risk, trip history and active operations. No credit bureau, banking or external underwriting data.")
    r=db.query("SELECT * FROM receivables WHERE owner_id=?",(owner_id,))
    metric_row([("Unpaid freight invoices",money(r.loc[r.status=="Unpaid","amount"].sum()),None),("Completed trips",int((trips.status=="Completed").sum()),None),("Fleet vehicles",len(vehicles),None),("Recorded spend",money(trips.spent.sum()),None)])

def finance_products():
    page_heading("Explore financing products","Calculate indicative terms and record an enquiry. Authorize sharing from Enquiry pipeline before OurAdmin can route it to an eligible lending partner.")
    w,b,f=st.tabs(["Working capital","Freight bill discounting","Fuel credit"])
    with w:
        a,z=st.columns([1,1])
        with a,st.container(border=True):
            section("Working capital loan")
            amt=st.number_input("Requested principal (₹)",min_value=10000,value=500000,step=25000,key="wc_amt")
            months=st.slider("Tenure (months)",3,36,12,key="wc_tenure")
            rate=st.slider("Illustrative annual rate (%)",6.0,30.0,14.0,.5,key="wc_rate")
            monthly=rate/1200
            emi=amt*monthly*(1+monthly)**months/((1+monthly)**months-1)
            interest=emi*months-amt
            if st.button("Submit working capital enquiry",type="primary",key="wc_submit"):
                handle(lambda:lf.submit(account["username"],"Working capital",amt,months*30,{"annual_rate":rate,"monthly_emi":round(emi,2),"note":"Illustrative only"}),"Enquiry recorded — open Enquiry pipeline for owner consent")
        with z,st.container(border=True):
            section("Repayment illustration")
            metric_row([("Monthly EMI",money(emi),None),("Total interest",money(interest),None)])
            plot(px.pie(names=["Principal","Interest"],values=[amt,interest],hole=.65,color_discrete_sequence=[TEAL,GOLD]))
            st.caption("Reducing balance EMI. Excludes fees, taxes and lender-specific terms.")
    with b:
        r=db.query("SELECT * FROM receivables WHERE status='Unpaid' AND owner_id=?",(owner_id,))
        a,z=st.columns([1,1])
        with a,st.container(border=True):
            section("Freight receivable financing","Pick a synthetic invoice and choose advance terms.")
            table(r,["id","customer","amount","days"],["amount"])
            rid=st.selectbox("Invoice",r.id.tolist(),format_func=lambda x:f"{x} · {r.set_index('id').loc[x,'customer']}",key="bill")
            rr=r.set_index("id").loc[rid]
            advance=st.slider("Advance against invoice (%)",50,100,90,key="bill_adv")
            rate=st.slider("Annual discount rate (%)",5.0,28.0,12.0,.5,key="bill_rate")
            principal=float(rr.amount)*advance/100;fee=principal*rate/100*rr.days/365;proceeds=principal-fee
            already=db.query("SELECT details FROM applications WHERE product='Bill discounting' AND owner_id=?",(owner_id,))
            existing=any(json.loads(x).get("invoice_id")==rid for x in already.details)
            if existing:st.info("Enquiry already recorded for this invoice.")
            if st.button("Submit bill discounting enquiry",type="primary",disabled=existing,key="bill_submit"):
                handle(lambda:lf.submit(account["username"],"Bill discounting",principal,int(rr.days),{"invoice_id":rid,"face_value":float(rr.amount),"net_proceeds":round(proceeds,2),"annual_rate":rate}),"Enquiry recorded — open Enquiry pipeline for owner consent")
        with z,st.container(border=True):
            section("Invoice cash-flow illustration")
            metric_row([("Invoice face value",money(rr.amount),None),("Immediate net proceeds",money(proceeds),None)])
            table(pd.DataFrame({"Component":["Invoice face value","Gross advance","Discount charge","Net advance today","Unadvanced reserve at maturity*"],"Amount":[rr.amount,principal,fee,proceeds,rr.amount-principal]}),moneycols=["Amount"])
            st.caption(f"Simple discount charge = gross advance × annual rate × {rr.days}/365. *Reserve release assumes full buyer collection; excludes fees, taxes and recourse arrangements.")
    with f:
        a,z=st.columns(2)
        with a,st.container(border=True):
            section("Fuel credit line","Model a short-term operating expense credit facility.")
            limit=st.number_input("Illustrative line size (₹)",min_value=10000,value=250000,step=10000,key="fuel_limit")
            utilization=st.slider("Expected utilization (%)",10,100,70,key="fuel_util")
            tenure=st.slider("Draw duration (days)",7,90,30,key="fuel_days")
            rate=st.slider("Annual interest rate (%)",5.0,30.0,16.0,.5,key="fuel_rate")
            draw=limit*utilization/100;interest=draw*rate/100*tenure/365
            if st.button("Submit fuel credit enquiry",type="primary",key="fuel_submit"):
                handle(lambda:lf.submit(account["username"],"Fuel credit",limit,tenure,{"utilization":utilization,"annual_rate":rate,"draw":draw}),"Enquiry recorded — open Enquiry pipeline for owner consent")
        with z,st.container(border=True):
            section("Draw and repayment")
            metric_row([("Expected draw",money(draw),None),("Interest",money(interest),None)])
            st.metric("Illustrative repayment",money(draw+interest))
            st.progress(utilization/100)
            st.caption(f"Unutilized line: {money(limit-draw)}. Simple interest on utilized amount for {tenure} days.")
    st.info("All financing terms are configurable assumptions. Real financing would require lender underwriting, compliance checks and contractual terms. Enquiries, lender decisions and funding stay entirely within this simulation.")

def pipeline():
    owner_pipeline(account)

with phase3, st.container(key="finance_workspace"):
    if role=="Driver":driver_activity()
    else:
        t=st.tabs(["Fleet credit profile","Finance products","Enquiry pipeline"])
        with t[0]:credit()
        with t[1]:finance_products()
        with t[2]:pipeline()

st.markdown('<div class="footer"><span>RaahiFin · Proof of concept</span><span>Synthetic data · Payment simulation · Not a regulated payment or lending service</span></div>',unsafe_allow_html=True)
