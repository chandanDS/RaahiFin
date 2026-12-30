"""Native Streamlit workspaces for the simulated RaahiFin finance journey."""
import html, json
import pandas as pd
import plotly.express as px
import streamlit as st
import lending as lf
from proofs import EXTENSIONS
from branding import NAME, DESCRIPTION_HTML, SLOGAN_HTML, workspace_hero_class

def esc(v):return html.escape(str(v))
def money(v):
    v=float(v)
    return f"₹{v/1e7:,.2f} Cr" if abs(v)>=1e7 else f"₹{v/1e5:,.2f} L" if abs(v)>=1e5 else f"₹{v:,.2f}"

def stats(items):
    cards=[]
    for label,value,detail in items:
        tone="focus" if label in {"Running facilities","Net disbursed","Expected net funds","Collected","Credit readiness","Offers available"} else "warning" if label in {"Outstanding","In review","High-risk requests","Unpaid freight invoices"} else ""
        cards.append(f'<div class="kpi-card {tone}"><div class="kpi-label">{esc(label)}</div><div class="kpi-value">{esc(value)}</div><div class="kpi-detail">{esc(detail)}</div></div>')
    st.markdown('<div class="kpi-grid">'+"".join(cards)+'</div>',unsafe_allow_html=True)

def heading(title,sub=""):
    st.markdown(f'<div class="page-heading"><h2>{esc(title)}</h2><p>{esc(sub)}</p></div>',unsafe_allow_html=True)

def section(title,sub=""):
    st.markdown(f'<div class="sec">{esc(title)}</div>'+ (f'<div class="sub">{esc(sub)}</div>' if sub else ''),unsafe_allow_html=True)

def act(fn,msg):
    try:result=fn()
    except (ValueError,RuntimeError) as e:
        st.error(str(e));return
    st.session_state["lending_flash"]=msg+(f" · {result}" if result else "")
    st.rerun()

def flash():
    if "lending_flash" in st.session_state:st.success(st.session_state.pop("lending_flash"))

def df_table(df,fields,moneycols=(),key=None):
    if df.empty:
        st.caption("No records yet.");return
    d=df[list(fields)].copy().rename(columns=fields)
    cfg={fields[k]:st.column_config.NumberColumn(fields[k],format="₹ %.2f") for k in moneycols if k in fields}
    st.dataframe(d,hide_index=True,width="stretch",column_config=cfg,key=key,height=min(410,max(128,44+40*len(d))),row_height=40)

CASE_FIELDS={"id":"Enquiry","company":"Business","product":"Product","amount":"Requested amount","status":"Stage","partner":"Assigned partner","updated_at":"Updated"}

def portal_bar_chart(series,label,key):
    frame=series.rename(label).reset_index()
    frame.columns=["Category",label]
    fig=px.bar(frame,x=label,y="Category",orientation="h",color_discrete_sequence=["#08796f"])
    fig.update_layout(
        height=max(240,80+42*len(frame)),margin=dict(l=8,r=12,t=14,b=35),
        paper_bgcolor="rgba(0,0,0,0)",plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Inter, Segoe UI, Arial, sans-serif",size=13,color="#30434b"),
        showlegend=False, bargap=.35
    )
    fig.update_xaxes(gridcolor="#e3e9ea",automargin=True,tickfont=dict(size=12))
    fig.update_yaxes(title=None,automargin=True,tickfont=dict(size=12),autorange="reversed")
    st.plotly_chart(fig,width="stretch",key=key,config={"displayModeBar":False,"responsive":True})

def queue(account,frame,prefix):
    if frame.empty:
        st.info("No enquiries in this workspace yet. Enquiries appear here when the transport owner submits them and routing is completed.")
        return None
    with st.container(border=True,key=prefix+"_filters"):
        a,b=st.columns([1,1])
        with a:
            stage=st.selectbox("Stage",["All"]+list(lf.STAGES),key=prefix+"_stage")
        with b:
            product=st.selectbox("Product",["All"]+list(lf.PRODUCTS),key=prefix+"_product")
    f=frame.copy()
    if stage!="All":f=f[f.status.eq(stage)]
    if product!="All":f=f[f["product"].eq(product)]
    df_table(f,CASE_FIELDS,("amount",),key=prefix+"_table")
    if f.empty:return None
    labels={r.id:f"{r.company} · {r['product']} · {r.id} · {r.status}" for _,r in f.iterrows()}
    return st.selectbox("Open an enquiry",f.id.tolist(),format_func=lambda x:labels[x],key=prefix+"_case")

def case_header(r):
    with st.container(border=True):
        heading(r["product"],f"{r['id']} · {r['status']}")
        stats([("Requested amount",money(r["amount"]),"Requested, not sanctioned"),("Tenure",f"{r['tenure']} days","Original enquiry"),("Assigned lender",r["partner"],"One institution at a time")])
        if r["consent_at"]:st.caption(f"Owner sharing consent recorded: {r['consent_at']}")
        else:st.caption("No sharing consent recorded.")
        details=r["details"]
        with st.expander("Original financing assumptions"):
            st.json(details,expanded=False)

def profile(r):
    s=r["snapshot"]
    if not s:
        st.info("The operating profile is captured only after the transport owner authorizes sharing.")
        return
    with st.container(border=True):
        section("Business & operating profile","Owner-authorized snapshot at the time of consent. Indicative; not verified underwriting data.")
        st.markdown(f"**{esc(s['company'])}** · {esc(s['city'])} · {esc(s['owner'])}")
        stats([("Fleet vehicles",s["vehicles"],"Registered records"),("Completed trips",s["completed_trips"],"Recorded history"),("Unpaid freight invoices",money(s["unpaid_invoices"]),"Illustrative receivables"),("Recorded spend",money(s["recorded_spend"]),"All recorded trips")])
        stats([("Active trips",s["active_trips"],"At consent"),("High-risk requests",f"{s['high_risk_requests']} / {s['total_requests']}","Review signals, not fraud findings"),("Credit readiness",f"{s['score']} / 100","Not a lender or bureau score")])
        with st.expander("Explainable operating score"):
            for label,num in s["score_components"].items():st.write(f"{label}: **{num} points**")
        st.caption("Driver records, payment credentials and trip-level evidence are not shared in this profile.")

def events(user,case,prefix):
    with st.expander("Activity & audit trail",expanded=False):
        df_table(lf.timeline(user,case),{"at":"Time","actor_role":"Actor role","action":"Event","detail":"Detail"},key=prefix+"_events")

def offer_panel(user,case,prefix):
    offers=lf.offers(user,case)
    if offers.empty:return None
    df_table(offers,{"id":"Offer","partner":"Lender","amount":"Amount / limit","annual_rate":"Rate %","tenure_days":"Days","status":"Status"},("amount",),key=prefix+"_offers")
    row=offers.iloc[0];t=json.loads(row.terms)
    with st.container(border=True):
        section("Latest offer",f"{row.partner} · {row.status} · {row.id}")
        stats([("Offer amount / limit",money(row.amount),f"{row.annual_rate:g}% annually"),("Expected net funds",money(t["net_disbursed"]),"After modeled charges"),("Total scheduled dues",money(t["total_due"]),"Illustrative repayment")])
        st.write(f"Tenure: **{int(row.tenure_days)} days** · Interest / discount: **{money(t['interest'])}** · Fee: **{money(row.processing_fee)}**")
        if t["emi"]:st.write(f"Monthly EMI: **{money(t['emi'])}**")
        st.caption(t.get("note",""))
        st.caption("Indicative terms only. No contract, sanction letter, actual credit approval or legal acceptance.")
    return row

def portfolio_case(account,case,prefix,record=False):
    user=account["username"];loan,schedule,payments=lf.loan_detail(user,case)
    if not loan:return
    with st.container(border=True):
        section("Simulated financing & repayment ledger",f"{loan['id']} · {loan['status']} · {loan['reference']}")
        stats([("Net disbursed",money(loan["net_disbursed"]),"No real transfer"),("Scheduled dues",money(loan["total_due"]),"Based on offer"),("Outstanding",money(loan["outstanding"]),"Remaining installments"),("Collected",money(loan["total_due"]-loan["outstanding"]),"Simulated receipts")])
        df_table(schedule,{"seq":"Installment","due_date":"Due date","amount":"Due amount","paid":"Paid","outstanding":"Outstanding","status":"Status"},("amount","paid","outstanding"),key=prefix+"_schedule")
        section("Repayment history")
        df_table(payments,{"at":"Date","amount":"Amount","reference":"Simulation reference","note":"Note"},("amount",),key=prefix+"_repayments")
        if record and loan["status"]=="Running":
            with st.form(prefix+"_repayment_form"):
                amt=st.number_input("Simulated collection amount (₹)",min_value=.01,max_value=float(loan["outstanding"]),value=float(loan["outstanding"]),step=100.0,key=prefix+"_repay_amount")
                note=st.text_area("Repayment note",value="Simulated collection against outstanding dues",key=prefix+"_repay_note")
                submitted=st.form_submit_button("Record simulated repayment",type="primary")
            if submitted:act(lambda:lf.repay(user,case,amt,note),"Repayment recorded")

def owner_pipeline(account):
    heading("Financing enquiries","Track the journey from your request to partner review, offer, funding and repayment.")
    flash();user=account["username"];frame=lf.cases(user)
    stats([("Enquiries",len(frame),"Your business only"),("Requested amount",money(frame.amount.sum()),"Enquiry value"),("Offers available",int(frame.status.eq("Offer issued").sum()),"Awaiting owner decision"),("Running facilities",int(frame.status.eq("Disbursed").sum()),"Simulated disbursements")])
    case=queue(account,frame,"owner_lending")
    if not case:return
    r=lf.case_detail(user,case);prefix="own_"+case;case_header(r)
    if r["status"]=="Enquiry recorded":
        with st.container(border=True):
            section("Authorize enquiry routing","OurAdmin will select one eligible partner. The partner receives the enquiry, business name, contact name and operating score summary, not driver-level records or credentials.")
            agree=st.checkbox("I authorize sharing this enquiry and limited illustrative business profile with one assigned lender.",key=prefix+"_consent")
            if st.button("Authorize & send to OurAdmin",type="primary",disabled=not agree,key=prefix+"_send"):
                act(lambda:lf.consent(user,case),"Enquiry sent to routing queue")
    if r["status"]=="Awaiting routing":st.info("OurAdmin is matching the requested product and amount to an active partner.")
    if r["status"] in ("Lender declined","Offer declined"):st.warning("OurAdmin may route this same enquiry to another eligible lender.")
    if r["status"] in ("Documents requested","Documents submitted","Under review"):
        docs=lf.documents(user,case)
        if not docs.empty:
            with st.container(border=True):
                section("Requested documents","Upload only fictional or redacted files; each upload is shared with the currently assigned lender.")
                df_table(docs,{"category":"Document","request_note":"Instructions","status":"Status","file_name":"File","review_note":"Lender feedback"},key=prefix+"_docs")
                pending=docs[docs.status.isin(["Requested","Needs resubmission"])]
                if not pending.empty:
                    di=st.selectbox("Document requested",pending.id.tolist(),format_func=lambda x:pending.set_index("id").loc[x,"category"],key=prefix+"_doc_id")
                    file=st.file_uploader("Upload PDF, image or TXT",type=["pdf","png","jpg","jpeg","webp","txt"],key=prefix+"_file_"+di)
                    note=st.text_input("Document note",key=prefix+"_note_"+di)
                    if st.button("Share document with assigned lender",disabled=file is None,key=prefix+"_upload_"+di,type="primary"):
                        act(lambda:lf.upload_document(user,case,di,file.name,file.getvalue(),note),"Document shared")
    offer=offer_panel(user,case,prefix)
    if r["status"]=="Offer issued" and offer is not None:
        st.caption("Your decision records only a simulated preference.")
        confirm=st.checkbox("I have reviewed the illustrative terms and wish to record acceptance.",key=prefix+"_accept_check")
        ac,de=st.columns(2)
        with ac:
            if st.button("Accept simulated offer",type="primary",disabled=not confirm,key=prefix+"_accept"):
                act(lambda:lf.decide_offer(user,case,offer.id,True),"Offer acceptance recorded")
        with de:
            if st.button("Decline offer",key=prefix+"_decline"):
                act(lambda:lf.decide_offer(user,case,offer.id,False),"Offer declined")
    portfolio_case(account,case,prefix)
    if r["status"] not in ("Offer accepted","Disbursed","Closed","Withdrawn"):
        with st.expander("Withdraw enquiry / revoke future sharing"):
            cb=st.checkbox("Confirm withdrawal of this enquiry.",key=prefix+"_withdraw_check")
            if st.button("Withdraw enquiry",disabled=not cb,key=prefix+"_withdraw"):
                act(lambda:lf.withdraw(user,case),"Enquiry withdrawn")
    events(user,case,prefix)

def admin_routing(account,frame):
    user=account["username"]
    heading("Enquiry routing desk","Route only owner-authorized enquiries to an active partner supporting the product and requested amount.")
    stats([("Total enquiries",len(frame),"All transport businesses"),("Awaiting owner consent",int(frame.status.eq("Enquiry recorded").sum()),"Not shared"),("Ready for routing",int(frame.status.isin(lf.ROUTABLE).sum()),"Consent recorded"),("Offers / facilities",int(frame.status.isin(["Offer issued","Offer accepted","Disbursed","Closed"]).sum()),"Across partners")])
    case=queue(account,frame,"admin_routing")
    if not case:return
    r=lf.case_detail(user,case);case_header(r);pfx="ar_"+case
    if r["status"] in lf.ROUTABLE:
        options=lf.eligible_partners(user,case)
        with st.container(border=True):
            section("Eligible partner matching","Active partners must cover the product and requested amount. This is routing, not credit underwriting.")
            if not options:st.warning("No eligible active partner. Review partner product coverage or onboarding.")
            else:
                df_table(pd.DataFrame(options),{"id":"Partner ID","name":"Lender","kind":"Type","min_amount":"Minimum","max_amount":"Maximum"},("min_amount","max_amount"),key=pfx+"_eligible")
                names={p["id"]:p["name"] for p in options}
                target=st.selectbox("Route to lender",list(names),format_func=lambda x:names[x],key=pfx+"_target")
                note=st.text_input("Routing reason",value="Product and requested amount within partner coverage",key=pfx+"_routing_note")
                if st.button("Route enquiry to selected lender",type="primary",key=pfx+"_route"):
                    act(lambda:lf.route(user,case,target,note),"Enquiry routed")
    elif not r["consent_at"]:st.warning("Cannot route: the Transport Owner has not authorized information sharing.")
    profile(r);offer_panel(user,case,pfx);events(user,case,pfx)

def admin_partners(account):
    user=account["username"];p=lf.partners(user)
    heading("Lender onboarding & coverage","Register fictional partner profiles and individual portal credentials. Activate manually after simulated onboarding review.")
    stats([("Partners",len(p),"Registered institutions"),("Active",int(p.status.eq("Active").sum()),"Receive new enquiries"),("Pending",int(p.status.eq("Pending review").sum()),"Awaiting activation"),("Paused",int(p.status.eq("Paused").sum()),"No new routing")])
    df_table(p,{"id":"ID","name":"Partner","kind":"Type","contact":"Contact","city":"City","products":"Supported products","min_amount":"Min ticket","max_amount":"Max ticket","status":"Status"},("min_amount","max_amount"),key="admin_partners_table")
    a,b=st.columns([1.15,1])
    with a,st.container(border=True):
        section("Onboard financial partner")
        with st.form("lender_onboarding_form"):
            name=st.text_input("Institution name",key="lp_name")
            kind=st.selectbox("Partner type",["NBFC","Bank","Other financial partner"],key="lp_kind")
            contact=st.text_input("Lender contact name",key="lp_contact")
            city=st.text_input("City",key="lp_city")
            products=st.multiselect("Supported finance products",list(lf.PRODUCTS),default=list(lf.PRODUCTS),key="lp_products")
            x,y=st.columns(2)
            with x:mn=st.number_input("Minimum ticket (₹)",min_value=1000,value=10000,step=10000,key="lp_min")
            with y:mx=st.number_input("Maximum ticket (₹)",min_value=1000,value=5000000,step=100000,key="lp_max")
            login=st.text_input("Portal username (lender. prefix)",placeholder="lender.partner",key="lp_login")
            pw=st.text_input("Temporary password",type="password",key="lp_password")
            submitted=st.form_submit_button("Register partner",type="primary")
        if submitted:act(lambda:lf.onboard(user,name,kind,contact,city,products,mn,mx,login,pw),"Partner registered; pending activation")
    with b,st.container(border=True):
        section("Partner review & activation","Review partner eligibility outside the prototype. The controls here record a simulated approval, not regulatory verification.")
        if not p.empty:
            names=p.set_index("id").name.to_dict()
            pid=st.selectbox("Select partner",p.id.tolist(),format_func=lambda x:names[x],key="lp_review_select")
            selected=p.set_index("id").loc[pid]
            st.write(f"Current status: **{selected.status}**")
            st.caption(selected.review_note or "No review note yet.")
            reviewed=st.checkbox("Partner agreement, product coverage and onboarding checks reviewed (simulation).",key="lp_review_check_"+pid)
            note=st.text_area("Review note",key="lp_review_note_"+pid)
            if st.button("Activate / resume partner",type="primary",disabled=not reviewed,key="lp_activate_"+pid):
                act(lambda:lf.set_partner_status(user,pid,"Active",note),"Partner activated")
            if selected.status=="Active" and st.button("Pause new routing",key="lp_pause_"+pid):
                act(lambda:lf.set_partner_status(user,pid,"Paused",note),"Partner paused for new routing")

def commercial():
    heading("Commercial model","Internal RaahiFin planning assumptions — not visible to transport owners or lenders.")
    a,b=st.columns(2)
    with a,st.container(border=True):
        section("Monthly assumptions")
        vehicles=st.number_input("Subscribed vehicles",min_value=1,value=5000,step=500,key="admin_biz_vehicles")
        price=st.number_input("Subscription / vehicle (₹)",min_value=0,value=200,step=25,key="admin_biz_price")
        adoption=st.slider("Premium adoption (%)",0,100,25,key="admin_biz_attach")
        premium=st.number_input("Premium / vehicle (₹)",min_value=0,value=75,step=25,key="admin_biz_premium")
        scans=st.number_input("Paid scans / month",min_value=0,value=10000,step=1000,key="admin_biz_scans")
        scan_price=st.number_input("Price / scan (₹)",min_value=0.0,value=2.0,step=.5,key="admin_biz_scanprice")
        cost=st.number_input("Monthly operating cost (₹)",min_value=0,value=400000,step=50000,key="admin_biz_cost")
    revenue=vehicles*price+vehicles*adoption/100*premium+scans*scan_price
    with b,st.container(border=True):
        section("Commercial outlook")
        stats([("Monthly revenue",money(revenue),"Estimated"),("Annual run rate",money(revenue*12),"Estimated"),("Monthly contribution",money(revenue-cost),"Revenue less entered cost"),("Margin",f"{(revenue-cost)/max(revenue,1):.1%}","Illustrative")])
        portal_bar_chart(pd.Series([vehicles*price,vehicles*adoption/100*premium,scans*scan_price],index=["Subscription","Premium","Scans"]),"Revenue (₹)","admin_commercial_revenue")
        st.caption("Lending referral fees, actual fees/taxes and acquisition costs are excluded.")

def lender_review(account,frame):
    user=account["username"];heading("Assigned enquiry inbox","Review only enquiries routed to your institution with owner consent.")
    case=queue(account,frame,"lender_inbox")
    if not case:return
    r=lf.case_detail(user,case);pfx="le_"+case;case_header(r);profile(r)
    if r["status"]=="Routed":
        if st.button("Start simulated underwriting review",type="primary",key=pfx+"_start"):
            act(lambda:lf.start_review(user,case),"Review started")
    if r["status"] in lf.REVIEW_STATES:
        if r["status"]!="Routed":
            with st.container(border=True):
                section("Document request & review","Request fictional or redacted KYC, financial, invoice or supporting files. Review manually; uploads are not externally verified.")
                docs=lf.documents(user,case)
                if not docs.empty:
                    df_table(docs,{"id":"Request","category":"Document","request_note":"Instructions","status":"Status","file_name":"File","review_note":"Review note"},key=pfx+"_docs")
                    submitted=docs[docs.status.eq("Submitted")]
                    if not submitted.empty:
                        di=st.selectbox("Submitted document",submitted.id.tolist(),format_func=lambda x:submitted.set_index("id").loc[x,"category"],key=pfx+"_review_doc")
                        name,mime,content=lf.get_document(user,case,di)
                        st.download_button("Inspect / download submitted proof",data=content,file_name=name,mime=mime,key=pfx+"_download_"+di)
                        revnote=st.text_input("Review feedback",key=pfx+"_doc_feedback_"+di)
                        x,y=st.columns(2)
                        with x:
                            if st.button("Mark reviewed",key=pfx+"_doc_ok_"+di):act(lambda:lf.review_document(user,case,di,True,revnote),"Document reviewed")
                        with y:
                            if st.button("Request resubmission",key=pfx+"_doc_resubmit_"+di):act(lambda:lf.review_document(user,case,di,False,revnote),"Resubmission requested")
                with st.form(pfx+"_doc_form"):
                    cat=st.selectbox("Document type",list(lf.DOC_TYPES),key=pfx+"_doc_cat")
                    instruction=st.text_input("Instructions to transport business",key=pfx+"_doc_instruction")
                    submit=st.form_submit_button("Request document")
                if submit:act(lambda:lf.request_document(user,case,cat,instruction),"Document requested")
            with st.container(border=True):
                section("Manual underwriting checklist","Illustrative human review only; no automatic credit decision, KYC, bureau or bank checks.")
                with st.form(pfx+"_checks_form"):
                    checks=[c for i,c in enumerate(lf.CHECKS) if st.checkbox(c,value=c in r["review_checks"],key=f"{pfx}_check_{i}")]
                    save=st.form_submit_button("Save review checkpoints")
                if save:act(lambda:lf.save_checks(user,case,checks),"Review checkpoints saved")
            with st.container(border=True):
                section("Create indicative finance offer","You can issue only after the saved checklist is complete and requested documents are reviewed.")
                amount=st.number_input("Approved offer amount / limit (₹)",min_value=1.0,max_value=float(r["amount"]),value=float(r["amount"]),step=1000.0,key=pfx+"_amount")
                rate=st.number_input("Annual illustrative rate (%)",min_value=0.0,max_value=50.0,value=min(50.,float(r["details"].get("annual_rate",14))),step=.5,key=pfx+"_rate")
                if r["product"]=="Working capital":
                    tenure=30*st.number_input("Tenure (months)",min_value=1,max_value=36,value=max(1,min(36,int(r["tenure"])//30)),key=pfx+"_months")
                else:
                    tenure=st.number_input("Tenure (days)",min_value=1,max_value=int(r["tenure"]) if r["product"]=="Bill discounting" else 90,value=int(r["tenure"]) if r["product"]=="Bill discounting" else min(90,int(r["tenure"])),key=pfx+"_days")
                fee=st.number_input("Processing fee (₹)",min_value=0.0,value=0.0,step=100.0,key=pfx+"_fee")
                note=st.text_area("Offer terms / conditions",value="Indicative simulated financing terms; subject to actual lender checks.",key=pfx+"_offer_note")
                try:
                    terms=lf.offer_terms(r["product"],amount,rate,tenure,fee,r["details"])
                    stats([("Net funds",money(terms["net_disbursed"]),"Illustrative"),("Interest / discount",money(terms["interest"]),"Excludes other charges"),("Total scheduled dues",money(terms["total_due"]),"Illustrative")])
                    valid=True
                except ValueError as e:st.warning(str(e));valid=False
                ready=r["status"]=="Under review" and set(r["review_checks"])==set(lf.CHECKS) and (docs.empty or docs.status.eq("Reviewed").all()) and valid
                if st.button("Issue indicative offer",type="primary",disabled=not ready,key=pfx+"_issue"):
                    act(lambda:lf.issue_offer(user,case,amount,rate,tenure,fee,note),"Offer issued to owner")
        with st.expander("Decline enquiry"):
            decline=st.text_area("Decision reason",key=pfx+"_decline_note")
            if st.button("Record lender decline",key=pfx+"_decline"):
                act(lambda:lf.decline(user,case,decline),"Enquiry declined; OurAdmin can reroute")
    offer_panel(user,case,pfx)
    if r["status"]=="Offer accepted":
        with st.container(border=True):
            section("Simulated disbursement","Owner accepted the indicative offer. This records a fictional disbursement and creates a repayment schedule. No money moves.")
            note=st.text_input("Disbursement note",value="Simulated disbursement against accepted offer",key=pfx+"_disb_note")
            confirm=st.checkbox("Confirm simulation only",key=pfx+"_disb_check")
            if st.button("Record simulated disbursement",type="primary",disabled=not confirm,key=pfx+"_disburse"):
                act(lambda:lf.disburse(user,case,note),"Disbursement recorded")
    portfolio_case(account,case,pfx,record=True);events(user,case,pfx)

def portfolio(account,frame,prefix,record=False):
    heading("Financed portfolio","Track simulated facilities, outstanding dues and repayment schedules.")
    f=frame[frame.status.isin(["Disbursed","Closed"])]
    balances=lf.financed_portfolio(account["username"])
    stats([("Facilities",len(f),"Simulated"),("Net funds disbursed",money(balances.net_disbursed.sum()),"Simulated net amount"),("Outstanding dues",money(balances.outstanding.sum()),"Remaining scheduled amount"),("Overdue amount",money(balances.overdue.sum()),"Outstanding past due date")])
    df_table(balances,{"id":"Enquiry","company":"Transport business","product":"Product","partner":"Partner","net_disbursed":"Net disbursed","outstanding":"Outstanding","overdue":"Overdue","status":"Facility status"},("net_disbursed","outstanding","overdue"),key=prefix+"_balances")
    case=queue(account,f,prefix)
    if case:portfolio_case(account,case,prefix+"_"+case,record)

def render_portal(account):
    role=account["role"];user=account["username"]
    lender_profile=lf.partners(user) if role=="Lender" else None
    brand=f"{NAME} OurAdmin" if role=="OurAdmin" else f"{NAME} Lender Portal"
    portal_description="Partner onboarding, consent-based routing and funding oversight" if role=="OurAdmin" else "Review assigned enquiries, issue terms and monitor repayments"
    institution="Platform operations" if role=="OurAdmin" else (lender_profile.iloc[0]["name"] if not lender_profile.empty else "Partner workspace")
    x,y=st.columns([5,1],vertical_alignment="center")
    with x:st.markdown(f'<div class="top-account"><div class="top-logo">RF</div><div><b>{esc(institution)}</b><span>{esc(account["display_name"])} · {esc(user)}</span></div><div class="top-role">{esc(role)}</div></div>',unsafe_allow_html=True)
    with y:
        if st.button("Log out",key="portal_logout",width="stretch"):st.session_state.clear();st.rerun()
    st.markdown(f'<div class="hero {workspace_hero_class(role)}"><div class="hero-main"><h1>{esc(brand)}</h1><p>{DESCRIPTION_HTML}</p><p class="brand-slogan">{SLOGAN_HTML}</p><p class="portal-description">{esc(portal_description)}</p></div><div class="hero-meta"><span class="hero-tag"><span class="dot"></span> Simulation only</span><span class="hero-role">{esc(institution)}</span></div></div>',unsafe_allow_html=True)
    flash()
    if role=="Lender" and (lender_profile.empty or lender_profile.iloc[0].status=="Pending review"):
        st.warning("Partner onboarding is pending. OurAdmin must activate your institution before you can see enquiries.")
        return
    frame=lf.cases(user)
    with st.container(key="product_phases"):
        if role=="OurAdmin":
            tabs=st.tabs(["**Enquiry Routing**","**Lender Onboarding**","**Portfolio Monitor**","**Commercial Model**"])
        else:tabs=st.tabs(["**Overview**","**Enquiry Inbox**","**Financed Portfolio**","**Partner Profile**"])
    if role=="OurAdmin":
        with tabs[0]:admin_routing(account,frame)
        with tabs[1]:admin_partners(account)
        with tabs[2]:portfolio(account,frame,"admin_portfolio")
        with tabs[3]:commercial()
    else:
        with tabs[0]:
            heading("Lending operations overview","Your institution’s assigned enquiries only; no cross-lender or unrestricted fleet access.")
            stats([("Assigned enquiries",len(frame),"Authorized leads"),("In review",int(frame.status.isin(lf.REVIEW_STATES).sum()),"Underwriting queue"),("Offers issued",int(frame.status.eq("Offer issued").sum()),"Owner decision pending"),("Running facilities",int(frame.status.eq("Disbursed").sum()),"Simulated loans")])
            if not frame.empty:
                portal_bar_chart(frame.status.value_counts(),"Enquiries","lender_overview_stages")
                df_table(frame,CASE_FIELDS,("amount",),key="lender_overview_table")
            else:st.info("Your inbox is ready. Ask OurAdmin to route an owner-authorized enquiry.")
        with tabs[1]:lender_review(account,frame)
        with tabs[2]:portfolio(account,frame,"lender_portfolio",record=True)
        with tabs[3]:
            heading("Your financial partner profile","Partner product coverage and routing status managed by OurAdmin.")
            p=lender_profile.iloc[0]
            stats([("Institution",p["name"],p["kind"]),("Coverage",p["city"],p["status"]),("Min ticket",money(p["min_amount"]),"Routing coverage"),("Max ticket",money(p["max_amount"]),"Routing coverage")])
            st.write("Supported products: "+", ".join(json.loads(p["products"])))
            st.caption(p["review_note"])
    st.caption("RaahiFin POC · All institutions and financing actions are illustrative. No real lending, KYC verification, consent transmission or money movement.")
