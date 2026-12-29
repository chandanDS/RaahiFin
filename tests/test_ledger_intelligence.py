import sys,tempfile,unittest
from datetime import date,timedelta
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pandas as pd
import data as db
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

if __name__=="__main__":unittest.main()
