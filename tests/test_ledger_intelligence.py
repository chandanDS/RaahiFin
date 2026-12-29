import sys,tempfile,unittest
from datetime import date,timedelta
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pandas as pd
import data as db
import auth
import ledger_intelligence as li

class LedgerIntelligenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory();cls.original=db.DB;db.DB=Path(cls.tmp.name)/"ledger.db";db.init()
    @classmethod
    def tearDownClass(cls):
        db.DB=cls.original;cls.tmp.cleanup()
    def test_01_scope_and_date_filters(self):
        t=db.trips_df();r=t.iloc[0]
        scoped=li.trip_scope(t,r.vehicle_id,r.driver_id,f"{r.origin} → {r.destination}",r.status,r.id)
        self.assertEqual(scoped.id.tolist(),[r.id])
        self.assertTrue(li.trip_scope(t,trip="FO-002-INVALID").empty)
        events=pd.DataFrame({"created_at":["2026-01-01","2026-01-02T23:59:59","",None],"amount":[1,2,4,8]})
        self.assertEqual(li.date_scope(events,"created_at",date(2026,1,1),date(2026,1,2)).amount.sum(),3)
        self.assertEqual(li.date_scope(events,"created_at").amount.sum(),15)
        self.assertTrue(li.date_scope(events,"created_at",date(2026,1,3),date(2026,1,2)).empty)
        self.assertTrue(li.date_scope(events.iloc[2:],"created_at",date(2026,1,1),None).empty)
        self.assertEqual(li.transaction_search(events,"2026-01-02",["created_at"]).amount.sum(),2)
    def test_02_synthetic_payment_and_expense_totals(self):
        for owner in ["FO-001","FO-002","FO-100"]:
            t,r,p,e,rb=db.trips_df(owner),db.requests_df(owner),db.payment_df(owner),db.expense_df(owner),db.reimbursement_df(owner)
            events=li.payment_events(p,r,rb,e)
            summary=li.payment_summary(events)
            self.assertAlmostEqual(summary["total"],p.loc[p.status.eq(li.SETTLED),"amount"].sum()+rb.loc[rb.status.eq("Approved"),"amount"].sum(),places=2)
            self.assertTrue(set(events.trip_id).issubset(set(t.id)))
            self.assertAlmostEqual(li.expense_summary(e)["total"],t.spent.sum(),places=2)
            self.assertAlmostEqual(li.expense_summary(e)["wallet"],t.wallet_spent.sum(),places=2)
            self.assertAlmostEqual(summary["direct"]+summary["wallet"]+summary["reimbursed"],summary["total"],places=2)
    def test_03_reimbursement_and_payment_do_not_duplicate_expense(self):
        owner="FO-002";t=db.trips_df(owner)
        rb=db.reimbursement_df(owner);claim=rb[rb.status.eq("Pending")].iloc[0];tid=claim.trip_id;eid=claim.expense_id
        initial=float(t.set_index("id").loc[tid,"spent"])
        db.decide_reimbursement(eid,"Approved","Reviewed synthetic proof","owner.fo-002",owner_id=owner)
        e=db.expense_df(owner);r=db.requests_df(owner);p=db.payment_df(owner);rb=db.reimbursement_df(owner)
        events=li.payment_events(p,r,rb,e)
        reimb=events[events.related_item.eq(eid)]
        self.assertEqual(len(reimb),1);self.assertEqual(reimb.iloc[0].payment_type,"Driver reimbursement")
        self.assertEqual(reimb.iloc[0].linked_expenses,1)
        self.assertAlmostEqual(db.trips_df(owner).set_index("id").loc[tid,"spent"],initial,places=2)
        self.assertAlmostEqual(li.expense_summary(e[e.trip_id.eq(tid)])["approved_reimbursement"],claim.amount,places=2)
    def test_04_reconciliation_closure_and_audit_linkage(self):
        owner="FO-003";t=db.trips_df(owner);r=db.requests_df(owner);rb=db.reimbursement_df(owner)
        recon=li.reconciliation(t,r,rb)
        self.assertTrue((recon.total_funds.round(2)==(t.budget+t.emergency_funding).round(2)).all())
        blocked=recon[recon.readiness.eq("Action required")]
        self.assertFalse(blocked.empty)
        with self.assertRaises(ValueError):db.close_trip(blocked.iloc[0].id,owner_id=owner)
        ready=recon[recon.readiness.eq("Ready to close")]
        self.assertFalse(ready.empty)
        tid=ready.iloc[0].id
        db.close_trip(tid,owner_id=owner,actor="owner.fo-003")
        self.assertEqual(db.trips_df(owner).set_index("id").loc[tid,"status"],"Completed")
        a=db.query("SELECT * FROM audit WHERE owner_id=?",(owner,))
        out=li.audit_events(a,db.trips_df(owner),r,db.expense_df(owner),db.payment_df(owner),db.query("SELECT id,name FROM drivers WHERE owner_id=?",(owner,)))
        event=out[out.action.eq("Trip reconciled")].iloc[0]
        self.assertEqual((event.trip_id,event.performed_by,event.event_type),(tid,"owner.fo-003","Trips & reconciliation"))
        self.assertFalse(out[out.action.eq("Workspace initialized")].trip_id.astype(bool).any())
    def test_05_empty_filters(self):
        owner="FO-001";p,r,rb,e=db.payment_df(owner),db.requests_df(owner),db.reimbursement_df(owner),db.expense_df(owner)
        events=li.payment_events(p.iloc[:0],r.iloc[:0],rb.iloc[:0],e.iloc[:0])
        self.assertEqual(li.payment_summary(events)["total"],0)
        self.assertEqual(li.expense_summary(e.iloc[:0])["total"],0)
        self.assertTrue(li.reconciliation(db.trips_df(owner).iloc[:0],r,rb).empty)

    def test_06_audit_business_labels_and_exact_typed_links(self):
        owner="FO-004";user="owner.fo-004"
        t=db.trips_df(owner).query("status=='Active'").iloc[0]
        merchant=db.query("SELECT id FROM merchants WHERE owner_id=? AND category!='NA' LIMIT 1",(owner,)).iloc[0].id
        request_id=db.submit_request(t.id,merchant,"Repair",1500,"Roadside repair","AUD-TEST-REPAIR","",{},10,[],owner_id=owner)
        db.decide(request_id,"Held",note="Awaiting proof",actor=user,owner_id=owner)
        db.decide(request_id,"Approved",1000,"Card top-up","Evidence checked",user,owner_id=owner)
        expense_id=db.log_expense(t.id,merchant,"Fuel",250,"AUD-TEST-FUEL","Self Fund",owner_id=owner,
                                  documents=[("receipt.txt",b"Illustrative fuel receipt for audit context")],note="Paid personally")
        claim_ref=db.decide_reimbursement(expense_id,"Approved","Proof checked",actor=user,owner_id=owner)
        finance_id=db.apply_finance("Working capital",250000,90,{},owner_id=owner)
        auth.init()
        username=auth.create_team_account(user,"audit-test-driver","test-pwd-123","Driver","Driver",t.driver_id)
        payment=db.payment_df(owner).query("request_id==@request_id").iloc[0]
        foreign_expense=db.expense_df("FO-005").iloc[0].id
        with db.connect() as c:
            db.audit(c,"Payment settled",payment.reference,"Simulation recorded","System",owner)
            db.audit(c,"Expense recorded",foreign_expense,"Foreign reference for test","System",owner)
            db.audit(c,"Trip reconciled",request_id,"Wrong-type reference for test","System",owner)
        original=db.query("SELECT * FROM audit WHERE owner_id=?",(owner,))
        resolved=li.audit_events(original,db.trips_df(owner),db.requests_df(owner),db.expense_df(owner),db.payment_df(owner),
                    db.query("SELECT id,name FROM drivers WHERE owner_id=?",(owner,)),
                    reimbursements=db.reimbursement_df(owner),
                    applications=db.query("SELECT id,product,amount,status FROM applications WHERE owner_id=?",(owner,)),
                    accounts=db.query("SELECT username,display_name,role,driver_id FROM accounts WHERE owner_id=?",(owner,)))
        def event(action,item=None):
            match=resolved[resolved.action.eq(action)]
            if item is not None:match=match[match["item"].eq(item)]
            self.assertEqual(len(match),1,(action,item))
            return match.iloc[0]
        setup=event("Workspace initialized")
        self.assertEqual(setup.related_record,"Transport workspace initialization")
        self.assertEqual(setup.link_status,"Workspace event")
        self.assertEqual(setup["item"],"SYSTEM")
        self.assertFalse(setup.related_reference)
        self.assertFalse(setup.trip_id)
        submitted=event("Request submitted",request_id)
        self.assertEqual(submitted.related_record,"Emergency request · Repair")
        self.assertEqual(submitted.related_reference,request_id)
        self.assertEqual((submitted.trip_id,submitted.vehicle,submitted.driver),(t.id,t.plate,t.driver))
        self.assertEqual(submitted.linked_amount,1500)
        held=event("Held",request_id)
        self.assertEqual(held.current_status,"Approved") # current context; historical action stays Held
        self.assertIn("Awaiting proof",held.detail)
        self.assertEqual(event("Approved",request_id).linked_amount,1500) # requested rather than approved amount
        expense=event("Expense recorded",expense_id)
        self.assertEqual(expense.related_record,"Expense · Fuel")
        self.assertEqual(expense.linked_amount,250)
        self.assertEqual(expense.funding_source,"Self Fund")
        claim=event("Reimbursement approved",expense_id)
        self.assertEqual(claim.related_record,"Self-funded claim · Fuel")
        self.assertEqual(claim.payment_reference,claim_ref)
        self.assertEqual(claim.current_status,"Approved")
        enquiry=event("Finance enquiry",finance_id)
        self.assertEqual(enquiry.related_record,"Finance enquiry · Working capital")
        self.assertEqual(enquiry.link_status,"Linked business record")
        self.assertFalse(enquiry.trip_id)
        team=event("Team account created",username)
        self.assertIn(t.driver,team.related_record)
        self.assertEqual(team.related_reference,username)
        self.assertEqual(team.link_status,"Linked business record")
        settled=event("Payment settled",payment.reference)
        self.assertEqual(settled.trip_id,t.id)
        self.assertEqual(settled.linked_amount,1000)
        for bad in (event("Expense recorded",foreign_expense),event("Trip reconciled",request_id)):
            self.assertEqual(bad.link_status,"Reference unavailable")
            self.assertEqual(bad.related_record,"Related record unavailable")
            self.assertFalse(bad.trip_id)
            self.assertFalse(bad.related_reference)
        self.assertTrue(set(resolved[resolved.trip_id.ne("")].trip_id).issubset(set(db.trips_df(owner).id)))
        pd.testing.assert_frame_equal(original,resolved[original.columns])
        pd.testing.assert_frame_equal(original,db.query("SELECT * FROM audit WHERE owner_id=?",(owner,)))

    def test_07_empty_and_ambiguous_audit_context(self):
        t=db.trips_df();r=db.requests_df();e=db.expense_df();p=db.payment_df()
        d=db.query("SELECT id,name FROM drivers WHERE owner_id='FO-001'")
        a=db.query("SELECT * FROM audit WHERE owner_id='FO-001'")
        empty=li.audit_events(a.iloc[:0],t,r,e,p,d)
        self.assertTrue(empty.empty)
        self.assertIn("related_record",empty)
        # A duplicate raw payment reference must not arbitrarily pick a trip.
        repeated=p.head(2).copy()
        repeated["reference"]="DUPLICATE-REFERENCE"
        forged=a.head(1).copy()
        forged["action"]="Payment settled";forged["item"]="DUPLICATE-REFERENCE"
        resolved=li.audit_events(forged,t,r,e,repeated,d).iloc[0]
        self.assertEqual(resolved.link_status,"Reference unavailable")
        self.assertFalse(resolved.trip_id)

if __name__=="__main__":unittest.main()
