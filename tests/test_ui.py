"""Login, role navigation, account creation and workflow integration."""
import tempfile,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from streamlit.testing.v1 import AppTest

class UIFlowTest(unittest.TestCase):
    def login(self,at,username,password="Demo@123"):
        if any(b.key=="landing_login" for b in at.button):
            at.button(key="landing_login").click().run()
            self.assertFalse(at.exception)
        at.text_input(key="login_user").set_value(username)
        at.text_input(key="login_pw").set_value(password)
        next(b for b in at.button if b.label=="Login").click().run()
        self.assertFalse(at.exception)
        return at
    def logout(self,at):
        key="portal_logout" if any(b.key=="portal_logout" for b in at.button) else "logout"
        at.button(key=key).click().run()
        self.assertFalse(at.exception)
        self.assertTrue(any(x.key=="landing_login" for x in at.button))
        self.assertFalse(at.text_input)
        self.assertFalse(at.tabs)
    def test_login_roles_and_transactions(self):
        import data as db
        original=db.DB
        with tempfile.TemporaryDirectory() as tmp:
            try:
                db.DB=Path(tmp)/"ui.db"
                app=Path(__file__).resolve().parents[1]/"app.py"
                at=AppTest.from_file(str(app),default_timeout=90).run()
                self.assertFalse(at.exception)
                # First-time visitors see the public product overview, not auth
                # fields, credentials or private business data. No seed DB yet.
                self.assertTrue(any(b.key=="landing_login" for b in at.button))
                self.assertTrue(any(b.key=="landing_signup" for b in at.button))
                self.assertFalse(at.text_input)
                self.assertFalse(at.tabs)
                self.assertFalse(at.dataframe)
                self.assertFalse(db.DB.exists())
                landing=" ".join(m.value for m in at.markdown)
                for text in ("How RaahiFin works","Emergency repair request","Fleet Expense Management","Fleet Financial Intelligence","Fleet Embedded Finance","Har safar ka financial saathi."):
                    self.assertIn(text,landing)
                self.assertNotIn("Demo@123",landing)
                self.assertNotIn("Finance Administrator",landing)
                self.assertNotRegex(landing,r"(?i)Phase\s+[123]")
                self.assertNotIn("Proof of concept · Fictional business data · No regulated payment or lending service.",landing)
                self.assertEqual(landing.count("Har safar ka financial saathi."),1)
                self.assertTrue(any("rf-public-brand-slogan" in m.value and "Trip expenses &amp; transport finance" in m.value for m in at.markdown))

                self.assertIn("Four connected workspaces",landing)
                self.assertIn("Embedded finance &amp; lending",landing)
                self.assertIn('<div class="rf-hero-layout">',landing)
                self.assertIn('<section class="rf-public-hero"',landing)
                self.assertIn('<section class="rf-showcase"',landing)
                # Create account directly opens the registration form.
                at.button(key="landing_signup").click().run()
                self.assertFalse(at.exception)
                self.assertEqual(at.segmented_control(key="auth_mode").value,"Create account")
                self.assertTrue(any(x.key=="signup_user" for x in at.text_input))
                self.assertFalse(any(x.key=="login_user" for x in at.text_input))
                at.button(key="auth_back_home").click().run()
                self.assertFalse(at.exception)
                self.assertTrue(any(b.key=="landing_login" for b in at.button))
                self.assertFalse(at.text_input)
                # Login opens only the sign-in screen and its test credentials.
                at.button(key="landing_login").click().run()
                self.assertFalse(at.exception)
                self.assertEqual(at.segmented_control(key="auth_mode").value,"Login")
                self.assertFalse(any(x.key in ("demo_org","demo_driver") for x in at.selectbox))
                self.assertFalse(any("Try a demo account" in m.value for m in at.markdown))
                self.assertFalse(any(x.key in ("demo_owner","demo_driver_button","demo_finance") for x in at.button))
                self.assertTrue(any("Demo@123" in m.value for m in at.markdown))
                self.assertFalse(any("finance.fo-001" in m.value for m in at.markdown))
                self.assertTrue(any("admin.raahifin" in m.value and "lender.setu" in m.value for m in at.markdown))
                self.assertFalse(at.tabs)
                self.assertTrue(any("Welcome back" in m.value for m in at.markdown))
                self.assertTrue(any('<h1 class="auth-name">RaahiFin</h1>' in m.value for m in at.markdown))
                self.assertTrue(any('<div class="auth-mark">RF</div>' in m.value for m in at.markdown))
                self.assertTrue(any("Trip expenses &amp; transport finance" in m.value and "Har safar ka financial saathi." in m.value for m in at.markdown))
                self.assertFalse(any("Every trip" in m.value for m in at.markdown))
                self.login(at,"owner.fo-001","wrong")
                self.assertTrue(any("Incorrect" in e.value for e in at.error))
                self.login(at,"owner.fo-001")
                self.assertFalse(at.sidebar)
                self.assertNotIn("Driver workspace",[t.label for t in at.tabs])
                self.assertIn("Team accounts",[t.label for t in at.tabs])
                self.assertNotIn("Reimbursements",[t.label for t in at.tabs])
                self.assertEqual(at.segmented_control(key="approval_type").value,"Emergency funding")
                # Live queue regression: the visible KPI and table must refer
                # to the same selected status, including historical decisions.
                import approval_queue as aq
                owner_rows=db.requests_df()
                for stage in aq.QUEUE_STAGES:
                    at.segmented_control(key="approval_stage").set_value(stage).run()
                    self.assertFalse(at.exception)
                    selected=aq.queue_view(owner_rows,stage)
                    self.assertTrue(any(f'<div class="kpi-label">{stage} requests</div><div class="kpi-value">{len(selected)}</div>' in m.value for m in at.markdown))
                    queue=next(f.value for f in at.dataframe if "risk_band" in f.value.columns and "merchant" in f.value.columns and "status" in f.value.columns)
                    self.assertEqual(set(queue.id),set(selected.id))
                at.segmented_control(key="approval_stage").set_value("Open").run()
                self.assertFalse(at.exception)

                self.assertTrue(any('expense-risk-card' in m.value for m in at.markdown))
                self.assertTrue(any('Selected trip settlement' in m.value for m in at.markdown))
                self.assertTrue(any('settlement-equation' in m.value for m in at.markdown))
                self.assertTrue(any(x.key=="ledger_vehicle" for x in at.selectbox))
                self.assertTrue(any(x.key=="ledger_payment_detail" for x in at.selectbox))
                self.assertTrue(any(x.key=="ledger_expense_detail" for x in at.selectbox))
                self.assertTrue(any(x.key=="ledger_audit_detail" for x in at.selectbox))
                self.assertTrue(any("Transport workspace initialization" in m.value for m in at.markdown))
                self.assertTrue(any("audit-related-record" in m.value for m in at.markdown))
                self.assertTrue(any(x.label=="Original audit reference & technical details" for x in at.expander))
                audit=next(f.value for f in at.dataframe if "related_record" in f.value.columns)
                self.assertIn("Transport workspace initialization",audit["related_record"].tolist())
                self.assertNotIn("SYSTEM",audit["related_record"].tolist())
                at.segmented_control(key="approval_type").set_value("Self-funded claims").run()
                self.assertFalse(at.exception)
                self.assertTrue(any("Self-funded reimbursement centre" in m.value for m in at.markdown))
                at.segmented_control(key="approval_type").set_value("Emergency funding").run()
                self.assertFalse(at.exception)
                phase_labels=["Fleet Expense Management","Fleet Financial Intelligence","Fleet Embedded Finance"]
                self.assertEqual([t.label.strip("*") for t in at.tabs if t.label.strip("*") in phase_labels],phase_labels)
                self.assertTrue(any("<h1>RaahiFin</h1>" in m.value and "Trip expenses &amp; transport finance" in m.value and "Har safar ka financial saathi." in m.value for m in at.markdown))
                self.assertTrue(any('<div class="top-logo">RF</div>' in m.value for m in at.markdown))
                self.assertTrue(any("Expenses that cost more than usual" in m.value for m in at.markdown))
                self.assertTrue(any("Repeated driver &amp; merchant requests" in m.value for m in at.markdown))
                self.assertTrue(any("Usual high-end" in f.value.columns for f in at.dataframe))
                self.assertTrue(any("Suggested action" in f.value.columns for f in at.dataframe))
                self.assertTrue(any("Which merchants should I check first?" in m.value for m in at.markdown))
                self.assertTrue(any("pre-assigned directory flag" in m.value for m in at.markdown))
                self.assertIn("Known in directory",at.selectbox(key="merchant_filter").options)
                self.assertNotIn("Demo verified",at.selectbox(key="merchant_filter").options)
                at.selectbox(key="merchant_filter").select("Needs checking").run()
                self.assertFalse(at.exception)
                at.selectbox(key="merchant_filter").select("All").run()
                self.assertFalse(at.exception)
                self.assertFalse(any(x.label=="What was Merchant Risk vs Spend?" for x in at.expander))
                self.assertTrue(any("What did similar past trips cost?" in m.value for m in at.markdown))
                self.assertFalse(any("Holdout MAE" in m.value for m in at.markdown))
                self.assertEqual(at.segmented_control(key="intelligence_scope_mode").value,"All")
                # Scoped selections must change the financial summary while phase 1/3 remain unfiltered.
                t=db.trips_df()
                vid=t.iloc[0].vehicle_id; did=t.iloc[0].driver_id
                at.segmented_control(key="intelligence_scope_mode").set_value("Fleet details").run()
                self.assertFalse(at.exception)
                self.assertIn("All vehicles",at.selectbox(key="intelligence_vehicle").options)
                at.selectbox(key="intelligence_vehicle").select(vid).run()
                self.assertFalse(at.exception)
                frame=next(f.value for f in at.dataframe if "Vehicle registration" in f.value.columns)
                self.assertEqual(set(frame["Vehicle ID"]),{vid})
                self.assertAlmostEqual(frame["Recorded expenses"].sum(),t[t.vehicle_id.eq(vid)].spent.sum(),places=2)
                at.segmented_control(key="intelligence_scope_mode").set_value("Driver details").run()
                self.assertFalse(at.exception)
                self.assertIn("All drivers",at.selectbox(key="intelligence_driver").options)
                at.selectbox(key="intelligence_driver").select(did).run()
                self.assertFalse(at.exception)
                frame=next(f.value for f in at.dataframe if "Driver name" in f.value.columns)
                self.assertEqual(set(frame["Driver ID"]),{did})
                self.assertAlmostEqual(frame["Recorded expenses"].sum(),t[t.driver_id.eq(did)].spent.sum(),places=2)
                inactive_id=next(x for x in db.query("SELECT id FROM drivers WHERE owner_id='FO-001'").id if x not in set(t.driver_id)) if len(set(t.driver_id))<120 else None
                if inactive_id is not None:
                    at.selectbox(key="intelligence_driver").select(inactive_id).run()
                    self.assertFalse(at.exception)
                    self.assertTrue(any("No trips match" in i.value for i in at.info))
                at.segmented_control(key="intelligence_scope_mode").set_value("All").run()
                self.assertFalse(at.exception)
                import intelligence as ai
                score,_=ai.credit_profile(db.trips_df(),db.requests_df(),db.expense_df())
                self.assertTrue(any(f'class="credit-score-number">{score}</span>' in m.value for m in at.markdown))
                self.assertFalse(any(x.key=="role" for x in at.selectbox))
                initial_ids=set(db.requests_df().id)
                selected_driver=db.trips_df().query("status=='Active'").iloc[0].driver_id
                self.logout(at); self.login(at,"driver."+selected_driver.lower())
                self.assertTrue(any("<h1>RaahiFin</h1>" in m.value and "Har safar ka financial saathi." in m.value for m in at.markdown))
                driver_labels=["My Trip & Wallet","Expenses & Emergency Funding","My Requests & Payments"]
                labels=[t.label.strip("*") for t in at.tabs]
                self.assertEqual([x for x in labels if x in driver_labels],driver_labels)
                self.assertFalse(set(labels)&set(phase_labels))
                self.assertFalse(any(x.key=="intelligence_scope_mode" for x in at.segmented_control))
                self.assertFalse(any(x.key in ("role","driver","owner_id") for x in at.selectbox))
                self.assertIn("Self Fund",at.selectbox(key="routine_source").options)
                at.selectbox(key="routine_cat").select("Unbilled Expenses").run()
                self.assertFalse(at.exception)
                self.assertEqual(at.selectbox(key="routine_merchant").options,["NA"])
                at.selectbox(key="routine_cat").select("Fuel").run()
                self.assertFalse(at.exception)
                selected_trip=at.selectbox(key="my_active_trip").value
                assigned=set(db.trips_df().query("driver_id == @selected_driver").id)
                self.assertIn(selected_trip,assigned)
                for f in at.dataframe:
                    if "trip_id" in f.value:self.assertTrue(set(f.value.trip_id).issubset(assigned))
                at.button(key="submit_em").click().run()
                self.assertFalse(at.exception)
                r=db.requests_df().loc[lambda f:~f.id.isin(initial_ids)].iloc[0]; rid=r.id
                self.assertEqual(r.trip_id,selected_trip)
                self.assertEqual(r.status,"Pending")
                self.logout(at);self.login(at,"owner.fo-001")
                at.selectbox(key="review_request").select(rid).run()
                self.assertFalse(at.exception)
                next(x for x in at.text_area if x.label=="Review note").set_value("Demo manual review.")
                next(b for b in at.button if b.label=="Approve & simulate").click().run()
                self.assertFalse(at.exception)
                self.assertEqual(db.scalar("SELECT status FROM requests WHERE id=?",(rid,)),"Approved")
                self.logout(at);self.login(at,"driver."+selected_driver.lower())
                self.assertTrue(any("request_id" in f.value and rid in set(f.value.request_id) for f in at.dataframe))
                self.logout(at);self.login(at,"finance.fo-002")
                self.assertTrue(any("Incorrect" in e.value for e in at.error))
                self.login(at,"owner.fo-002")
                self.assertTrue(any("<h1>RaahiFin</h1>" in m.value and "Har safar ka financial saathi." in m.value for m in at.markdown))
                self.assertTrue(any(t.label=="Team accounts" for t in at.tabs))
                allowed=set(db.trips_df("FO-002").id)
                for f in at.dataframe:
                    if "trip_id" in f.value:
                        rows=f.value
                        # The owner's own workspace initialization is intentionally
                        # shown in the audit trail even though it has no trip ID.
                        # All actual trip references must still belong to this owner.
                        if "link_status" in rows:
                            workspace=rows.trip_id.eq("") & rows.link_status.eq("Workspace event")
                            rows=rows.loc[~workspace]
                        self.assertTrue(set(rows.trip_id).issubset(allowed))
                self.logout(at);self.login(at,"admin.raahifin")
                self.assertEqual([t.label.strip("*") for t in at.tabs],["Enquiry Routing","Lender Onboarding","Portfolio Monitor","Commercial Model"])
                self.logout(at);self.login(at,"lender.setu")
                self.assertEqual([t.label.strip("*") for t in at.tabs],["Overview","Enquiry Inbox","Financed Portfolio","Partner Profile"])
                self.logout(at)
                at.button(key="landing_signup").click().run()
                self.assertEqual(at.segmented_control(key="auth_mode").value,"Create account")
                self.assertFalse(at.exception)
                for k,v in {"signup_name":"Chandan Demo","signup_company":"New Demo Transport","signup_city":"Bengaluru","signup_user":"new.test.owner","signup_pw":"LocalPass123","signup_confirm":"LocalPass123"}.items():
                    at.text_input(key=k).set_value(v)
                next(b for b in at.button if b.label=="Create account").click().run()
                self.assertFalse(at.exception)
                self.assertTrue(any("New Demo Transport" in m.value for m in at.markdown))
                self.assertEqual(len(db.owners_df()),101)
                self.assertEqual(db.owners_df().set_index("id").loc["FO-101","vehicle_count"],20)
                self.logout(at);self.login(at,"new.test.owner","LocalPass123")
                self.assertTrue(any("New Demo Transport" in m.value for m in at.markdown))
            finally:db.DB=original

if __name__=="__main__":unittest.main()
