import unittest,tempfile,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import data as db,auth,intelligence as ai
import pandas as pd
class AuthIntelligenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory();cls.original=db.DB;db.DB=Path(cls.tmp.name)/"auth.db";db.init();auth.init()
    @classmethod
    def tearDownClass(cls):db.DB=cls.original;cls.tmp.cleanup()
    def test_1_demo_roles(self):
        for u,role,owner in [("owner.fo-001","Transport Owner","FO-001"),("owner.fo-100","Transport Owner","FO-100"),("driver.o002-d001","Driver","FO-002")]:
            a=auth.authenticate(u,auth.DEMO_PASSWORD)
            self.assertEqual((a["role"],a["owner_id"]),(role,owner))
        self.assertIsNone(auth.authenticate("owner.fo-001","wrong"))
        self.assertIsNone(auth.authenticate("owner.fo-001","गलत"))
        self.assertIsNone(auth.authenticate("owner.fo-999","Demo@123"))
    def test_10_natural_seed_identities(self):
        owners=db.owners_df().query("id <= 'FO-100'")
        self.assertEqual(len(owners),100)
        self.assertEqual(owners.name.nunique(),100)
        self.assertEqual(owners.owner_name.nunique(),100)
        self.assertTrue(owners.owner_name.str.contains(" ").all())
        self.assertFalse(owners.name.str.contains(r"\b(?:demo|sample)\b",case=False,regex=True).any())
        self.assertFalse(db.query("SELECT name FROM merchants").name.str.contains(r"\b(?:demo|sample)\b",case=False,regex=True).any())
        self.assertFalse(db.query("SELECT bank FROM drivers").bank.str.contains("demo",case=False).any())
        self.assertFalse(db.query("SELECT customer FROM receivables").customer.str.contains(r"\b(?:demo|sample)\b",case=False,regex=True).any())
        self.assertTrue(db.query("SELECT upi FROM merchants WHERE category!='NA'").upi.str.endswith("@raahifin.invalid").all())
        a=auth.authenticate("owner.fo-001",auth.DEMO_PASSWORD)
        self.assertEqual(a["display_name"],owners.set_index("id").loc["FO-001","owner_name"])
        self.assertIsNone(auth.authenticate("finance.fo-001",auth.DEMO_PASSWORD))
        self.assertIsNone(auth.identity("finance.fo-100"))

    def test_2_registration_and_team(self):
        u=auth.create_transport_account("test-owner","TestPassword1","Demo Owner","New Transport","Bengaluru")
        a=auth.authenticate(u,"TestPassword1")
        org=a["owner_id"];self.assertEqual(org,"FO-101")
        self.assertEqual(db.owners_df().set_index("id").loc[org,"vehicle_count"],20)
        self.assertEqual(db.owners_df().set_index("id").loc[org,"name"],"New Transport")
        self.assertEqual(db.owners_df().set_index("id").loc[org,"owner_name"],"Demo Owner")
        self.assertIsNone(auth.authenticate("owner.fo-101",auth.DEMO_PASSWORD))
        row=db.query("SELECT salt,password_hash FROM accounts WHERE username=?",(u,)).iloc[0]
        self.assertNotEqual(row.password_hash,"TestPassword1")
        with self.assertRaises(ValueError):auth.create_transport_account(u,"TestPassword1","Dup","Dup","Pune")
        d=db.query("SELECT id,name FROM drivers WHERE owner_id=?",(org,)).iloc[0]
        auth.create_team_account(u,"team-driver","TestPassword2",d["name"],"Driver",d.id)
        self.assertEqual(auth.authenticate("team-driver","TestPassword2")["driver_id"],d.id)
        with self.assertRaises(ValueError):auth.create_team_account(u,"bad-driver","TestPassword2","Wrong","Driver","D001")
        with self.assertRaises(ValueError):auth.create_team_account("team-driver","bad-owner","TestPassword2","Finance","Finance administrator")
        with self.assertRaises(ValueError):auth.create_team_account(u,"old-finance","TestPassword2","Finance","Finance administrator")
        self.assertEqual(auth.team_accounts(u).role.unique().tolist(),["Driver"])
    def test_11_retired_finance_identity_preserved_but_disabled(self):
        with db.connect() as c:
            # Simulate a row created before the four-role upgrade.
            auth._insert(c,"historical.finance","OldPassword123","Historical Finance Contact","FO-001","Finance administrator")
            db.audit(c,"Historical finance review","LEGACY-TEST","Historical record","Finance administrator","FO-001")
        auth.init()
        self.assertIsNone(auth.authenticate("historical.finance","OldPassword123"))
        self.assertIsNone(auth.identity("historical.finance"))
        self.assertEqual(db.scalar("SELECT role FROM accounts WHERE username='historical.finance'"),"Finance administrator")
        self.assertEqual(db.scalar("SELECT count(*) FROM audit WHERE item='LEGACY-TEST'"),1)
        self.assertNotIn("historical.finance",auth.team_accounts("owner.fo-001").username.tolist())
        self.assertEqual(auth.authenticate("owner.fo-001",auth.DEMO_PASSWORD)["role"],"Transport Owner")
    def test_12_landing_role_and_journey_copy(self):
        source=(Path(__file__).resolve().parents[1]/"landing.py").read_text(encoding="utf-8")
        import re
        roles=source.split('<div class="rf-role-grid">',1)[1].split('<div class="rf-trust-note">',1)[0]
        self.assertEqual(re.findall(r"<h3>(.*?)</h3>",roles),["Transport Owner","Driver","OurAdmin","Lender"])
        self.assertIn("Embedded finance &amp; lending",source)
        self.assertIn("Trip expenses &amp; emergency funding",source)
        self.assertNotIn("Finance Administrator",source)
        self.assertNotIn("Demo@123",source)
    def test_3_relationship_ids(self):
        r=pd.DataFrame([
            ("A","D1","Same Name","M1","Garage",100,65,"2026-12-01"),
            ("B","D1","Same Name","M1","Garage",200,10,"2026-12-02"),
            ("C","D1","Same Name","M2","Other",300,10,"2026-12-03"),
            ("D","D2","Same Name","M1","Garage",100,75,"2026-12-04"),
            ("E","D1","Same Name","NA","NA",100,50,"2026-12-05")],
            columns=["id","driver_id","driver","merchant_id","merchant","amount","risk","created_at"])
        out=ai.driver_merchant_signals(r)
        self.assertEqual(len(out),1);self.assertEqual(out.iloc[0].requests,2)
        self.assertEqual(out.iloc[0].share_pct,67);self.assertEqual(out.iloc[0].high_claims,1)
    def test_4_outliers(self):
        trips=pd.DataFrame({"id":["T1","T2"],"status":["Completed","Active"]})
        e=pd.DataFrame([("T1","Fuel",100)]*20+[("T2","Fuel",250),("T2","Tyre",500)],columns=["trip_id","category","amount"])
        out,stats=ai.expense_outliers(e,trips)
        self.assertEqual(len(out),1);self.assertEqual(out.iloc[0].extra_amount,150)
        self.assertEqual(out.iloc[0].usual_high,100)

    def test_5_repeat_merchant_visits(self):
        e=pd.DataFrame([("E1","T1","D1","A","M1","Garage",100),("E2","T1","D1","A","M1","Garage",150),("E3","T2","D1","A","M1","Garage",250),("E4","T2","D1","A","M2","Fuel",500)],columns=["id","trip_id","driver_id","driver","merchant_id","merchant","amount"])
        visits=ai.driver_merchant_visits(e)
        self.assertEqual(len(visits),1)
        self.assertEqual(visits.iloc[0].trips,2)
        self.assertEqual(visits.iloc[0].expenses_booked,3)
        self.assertEqual(visits.iloc[0].share_pct,50)

    def test_6_merchant_review_summary(self):
        merchants=pd.DataFrame([
            ("M1","Fuel",1,20),("M2","Repair",0,80),("M3","Tyre",1,5),("M4","Fuel",1,90),("NA","NA",0,0)],
            columns=["id","category","verified","risk"])
        expenses=pd.DataFrame([("E1","M1",1000,"D1"),("E2","M2",2000,"D2"),("E3","M3",3000,"D2"),("E4","M4",4000,"D3"),("E5","NA",500,"D3")],columns=["id","merchant_id","amount","driver_id"])
        requests=pd.DataFrame([("R1","M1",65,"Rejected"),("R2","M3",20,"Approved"),("R3","NA",90,"Pending")],columns=["id","merchant_id","risk","status"])
        m=ai.merchant_review_summary(merchants,expenses,requests).set_index("id")
        self.assertNotIn("NA",m.index)
        self.assertEqual(m.spend.sum(),10000)
        self.assertEqual(m.loc[m.needs_review,"spend"].sum(),3000)
        self.assertEqual(m.loc["M1","high_claims"],1)
        self.assertTrue(m.loc["M2","needs_review"])
        self.assertFalse(m.loc["M3","needs_review"])
        # A high static sample score alone must not affect the new review ranking.
        self.assertFalse(m.loc["M4","needs_review"])

    def test_7_scope_and_entity_breakdowns(self):
        t=db.trips_df()
        e=db.expense_df();r=db.requests_df()
        vehicle=t.iloc[0].vehicle_id;driver=t.iloc[0].driver_id
        for kwargs,column,value in [({"vehicle_id":vehicle},"vehicle_id",vehicle),({"driver_id":driver},"driver_id",driver)]:
            st,se,sr=ai.intelligence_scope(t,e,r,**kwargs)
            self.assertTrue(st[column].eq(value).all())
            self.assertTrue(set(se.trip_id).issubset(st.id))
            self.assertTrue(set(sr.trip_id).issubset(st.id))
            self.assertAlmostEqual(st.spent.sum(),se.amount.sum(),places=2)
            dimension="Fleet details" if column=="vehicle_id" else "Driver details"
            summary=ai.entity_spend_summary(st,sr,dimension)
            self.assertEqual(len(summary),1)
            self.assertEqual(summary.iloc[0].high_risk_requests,int(sr.risk.ge(60).sum()))
            self.assertAlmostEqual(summary.iloc[0].total_spent,se.amount.sum(),places=2)
        st,se,sr=ai.intelligence_scope(t,e,r)
        self.assertEqual(len(st),len(t));self.assertEqual(len(se),len(e));self.assertEqual(len(sr),len(r))
        st,se,sr=ai.intelligence_scope(t,e,r,driver_id="not-present")
        self.assertTrue(st.empty and se.empty and sr.empty)
    def test_8_comparable_trip_history(self):
        t=pd.DataFrame([
            ("T1","Completed","A","B",100,1000,"2026-12-01"),
            ("T2","Completed","A","B",110,1500,"2026-12-02"),
            ("T3","Completed","A","B",95,2000,"2026-12-03"),
            ("T4","Completed","B","A",100,9999,"2026-12-04"),
            ("T5","Active","A","B",100,9999,"2026-12-05"),
            ("T6","Completed","A","B",300,9999,"2026-12-06")
        ],columns=["id","status","origin","destination","km","spent","start_date"])
        x=ai.comparable_trip_history(t,"A","B",100,1600)
        self.assertTrue(x["enough"]); self.assertEqual(x["count"],3)
        self.assertEqual(x["typical"],1500);self.assertEqual(x["covered"],2)
        self.assertEqual(x["gap"],100)
        fallback=ai.comparable_trip_history(t,"C","D",100,1600)
        self.assertEqual(fallback["match"],"Similar distance, any route");self.assertEqual(fallback["count"],4)
        few=ai.comparable_trip_history(t.iloc[:2],"A","B",100,1600)
        self.assertFalse(few["enough"]);self.assertIsNone(few["typical"])
        empty=ai.comparable_trip_history(t,"A","B",800,1600)
        self.assertEqual(empty["count"],0)
    def test_9_scoped_expenses_with_org_wide_reference(self):
        refs=pd.DataFrame([("T1","Fuel",100)]*20,columns=["trip_id","category","amount"])
        ref_trips=pd.DataFrame({"id":["T1"],"status":["Completed"]})
        target=pd.DataFrame([("T2","Fuel",250)],columns=["trip_id","category","amount"])
        target_trips=pd.DataFrame({"id":["T2"],"status":["Active"]})
        out,stats=ai.expense_outliers(target,target_trips,reference_expenses=refs,reference_trips=ref_trips)
        self.assertEqual(len(out),1);self.assertEqual(out.iloc[0].trip_id,"T2")
        self.assertEqual(out.iloc[0].extra_amount,150)
