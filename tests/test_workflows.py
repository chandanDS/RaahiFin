"""Executable repository workflow tests: python -m unittest discover -s tests -v"""
import tempfile, unittest, sys, io, json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import data as db
import intelligence as ai
from PIL import Image, ImageDraw, ImageFont

class WorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        cls.original=db.DB
        db.DB=Path(cls.tmp.name)/"test.db";db.init()
    @classmethod
    def tearDownClass(cls):
        db.DB=cls.original;cls.tmp.cleanup()
    def seed(self):
        t=db.trips_df().query("status=='Active'").iloc[0]
        m=db.query("SELECT * FROM merchants WHERE verified=1 AND owner_id='FO-001'").iloc[0]
        return t,m
    def request(self,invoice,amount=8500,risk=14,findings=None):
        t,m=self.seed()
        rid=db.submit_request(t.id,m.id,"Repair",amount,"Unexpected repair",invoice,"",{"source":"Synthetic sample","amount":amount,"vehicle":t.plate},risk,findings or [])
        return rid,t,m
    def test_01_seed(self):
        self.assertEqual(db.scalar("SELECT COUNT(*) FROM vehicles WHERE owner_id='FO-001'"),100)
        self.assertEqual(db.scalar("SELECT COUNT(*) FROM drivers WHERE owner_id='FO-001'"),120)
        self.assertEqual(len(db.trips_df()),300)
        self.assertGreaterEqual(len(db.expense_df()),5000)
        self.assertEqual(len(db.requests_df()),200)
        self.assertEqual(len(db.query("SELECT * FROM merchants WHERE owner_id='FO-001'")),51)
        self.assertEqual(len(db.owners_df()),100)
        self.assertEqual(db.owners_df().vehicle_count.min(),20)
        self.assertGreater(db.owners_df().vehicle_count.max(),100)
        before=db.scalar("SELECT COUNT(*) FROM vehicles")
        db.init()
        self.assertEqual(db.scalar("SELECT COUNT(*) FROM vehicles"),before)
        self.assertEqual(len(db.trips_df()),300)
    def test_02_merchant_partial_payment(self):
        rid,t,m=self.request("TEST-PARTIAL")
        db.decide(rid,"Approved",4000,"Merchant UPI","Reviewed sample")
        after=db.trips_df().set_index("id").loc[t.id]
        self.assertAlmostEqual(after.spent-t.spent,4000)
        self.assertAlmostEqual(after.emergency_funding-t.emergency_funding,4000)
        self.assertAlmostEqual(after.balance,t.balance)
        self.assertEqual(db.scalar("SELECT COUNT(*) FROM payments WHERE request_id=?",(rid,)),1)
        with self.assertRaises(ValueError):db.decide(rid,"Approved",4000,"Merchant UPI","duplicate")
    def test_03_card_topup(self):
        rid,t,m=self.request("TEST-TOPUP")
        db.decide(rid,"Approved",5000,"Card top-up","Reviewed")
        after=db.trips_df().set_index("id").loc[t.id]
        self.assertAlmostEqual(after.balance-t.balance,5000)
        self.assertAlmostEqual(after.spent,t.spent)
        db.log_expense(t.id,m.id,"Repair",5000,"TEST-WALLET","Wallet spend")
        after2=db.trips_df().set_index("id").loc[t.id]
        self.assertAlmostEqual(after2.balance,t.balance)
    def test_04_hold_and_reject(self):
        rid,t,m=self.request("TEST-HOLD")
        db.decide(rid,"Held",note="Review required")
        db.decide(rid,"Rejected",note="Evidence insufficient")
        self.assertEqual(db.scalar("SELECT status FROM requests WHERE id=?",(rid,)),"Rejected")
        self.assertEqual(db.scalar("SELECT COUNT(*) FROM payments WHERE request_id=?",(rid,)),0)
    def test_05_high_risk_review_and_duplicate(self):
        rid,t,m=self.request("TEST-RISK",risk=80)
        with self.assertRaises(ValueError):db.decide(rid,"Approved",1000,"Driver bank transfer")
        db.decide(rid,"Approved",1000,"Driver bank transfer","Manual verification sample")
        score,findings,h=ai.assess(t.id,m.id,"Repair",8500,"TEST-RISK",None,{"amount":8500,"vehicle":t.plate,"source":"Synthetic sample"},m.upi)
        self.assertGreaterEqual(score,50)
        duplicate,_,_=self.request("TEST-RISK",risk=score,findings=findings)
        with self.assertRaises(ValueError):db.decide(duplicate,"Approved",1000,"Merchant UPI","Would be duplicate")
    def test_06_budget_constraints(self):
        t,m=self.seed()
        with self.assertRaises(ValueError):db.log_expense(t.id,m.id,"Fuel",max(t.balance,0)+1,"TOO-MUCH")
        with self.assertRaises(ValueError):db.create_trip(t.driver_id,t.vehicle_id,"A","B",200,10000)
    def test_07_trip_creation_closure(self):
        trips=db.trips_df()
        d=db.query("SELECT id FROM drivers WHERE owner_id='FO-001' AND id NOT IN (SELECT driver_id FROM trips WHERE status='Active')")
        v=db.query("SELECT id FROM vehicles WHERE owner_id='FO-001' AND id NOT IN (SELECT vehicle_id FROM trips WHERE status='Active')")
        tid=db.create_trip(d.iloc[0].id,v.iloc[0].id,"Bengaluru","Mysuru",150,8000)
        db.close_trip(tid)
        self.assertEqual(db.scalar("SELECT status FROM trips WHERE id=?",(tid,)),"Completed")
    def test_08_finance(self):
        id_=db.apply_finance("Working capital",250000,360,{"annual_rate":14})
        self.assertEqual(db.scalar("SELECT status FROM applications WHERE id=?",(id_,)),"Enquiry recorded")
        db.apply_finance("Bill discounting",100000,45,{"invoice_id":"FR-100"})
        with self.assertRaises(ValueError):db.apply_finance("Bill discounting",100000,45,{"invoice_id":"FR-100"})
    def test_09_projection_and_credit(self):
        b=ai.predict_budget(1000,5,95,3000,3,4)
        self.assertEqual(b["Fuel"],19000)
        self.assertGreater(sum(b.values()),19000)
        score,components=ai.credit_profile(db.trips_df(),db.requests_df(),db.expense_df())
        self.assertTrue(0<=score<=100)
        self.assertAlmostEqual(score,round(sum(components.values())))
    def test_11_self_fund_and_tenant_isolation(self):
        owner="FO-002"
        t=db.trips_df(owner).query("status=='Active'").iloc[0]
        merchant=owner+"-NA"
        note="Roadside assistance paid personally."
        png=io.BytesIO();Image.new("RGB",(10,10),"white").save(png,"PNG")
        docs=[("proof.png",png.getvalue()),("details.txt",b"Test receipt-free roadside payment, claim 11.")]
        with self.assertRaises(ValueError):db.log_expense(t.id,merchant,"Unbilled Expenses",500,"","Self Fund",owner_id=owner,note=note)
        with self.assertRaises(ValueError):db.log_expense(t.id,merchant,"Unbilled Expenses",500,"","Self Fund",owner_id="FO-001",documents=docs,note=note)
        eid=db.log_expense(t.id,merchant,"Unbilled Expenses",500,"","Self Fund",owner_id=owner,driver_id=t.driver_id,documents=docs,note=note)
        after=db.trips_df(owner).set_index("id").loc[t.id]
        self.assertAlmostEqual(after.balance,t.balance)
        self.assertAlmostEqual(after.spent-t.spent,500)
        self.assertAlmostEqual(after.pending_reimbursement-t.pending_reimbursement,500)
        self.assertEqual(len(db.list_documents("expense",eid,owner,t.driver_id)),2)
        self.assertTrue(db.list_documents("expense",eid,"FO-001").empty)
        self.assertTrue(db.list_documents("expense",eid,owner,"wrong-driver").empty)
        self.assertNotIn(eid,set(db.expense_df().id))
        with self.assertRaises(ValueError):db.decide_reimbursement(eid,"Approved","Reviewed",owner_id="FO-001")
        with self.assertRaises(ValueError):db.close_trip(t.id,owner_id=owner)
        ref=db.decide_reimbursement(eid,"Approved","Reviewed",owner_id=owner)
        self.assertTrue(ref.startswith("SIM-REIMB"))
        self.assertEqual(db.reimbursement_df(owner).set_index("expense_id").loc[eid,"status"],"Approved")
        final=db.trips_df(owner).set_index("id").loc[t.id]
        self.assertAlmostEqual(final.balance,t.balance)
        self.assertAlmostEqual(final.spent,after.spent)
        self.assertAlmostEqual(final.reimbursed-t.reimbursed,500)
        with self.assertRaises(ValueError):db.decide_reimbursement(eid,"Approved","Second decision",owner_id=owner)
        with self.assertRaises(ValueError):db.log_expense(t.id,merchant,"Unbilled Expenses",500,"","Self Fund",owner_id=owner,documents=docs,note=note)
    def test_12_unbilled_emergency(self):
        owner="FO-003";t=db.trips_df(owner).query("status=='Active'").iloc[0]
        args=(t.id,owner+"-NA","Unbilled Expenses",1200,"Roadside support","","",{},25,[])
        with self.assertRaises(ValueError):db.submit_request(*args,owner_id=owner)
        rid=db.submit_request(*args,owner_id=owner,driver_id=t.driver_id,documents=[("proof.txt",b"Roadside help example 12.")])
        self.assertEqual(len(db.list_documents("request",rid,owner)),1)
        self.assertNotIn(rid,set(db.requests_df().id))
        with self.assertRaises(ValueError):db.decide(rid,"Approved",1200,"Merchant UPI","Reviewed",owner_id=owner)
        with self.assertRaises(ValueError):db.decide(rid,"Approved",1200,"Card top-up","Reviewed",owner_id="FO-001")
        db.decide(rid,"Approved",1200,"Card top-up","Reviewed",owner_id=owner)
        self.assertAlmostEqual(db.trips_df(owner).set_index("id").loc[t.id,"balance"]-t.balance,1200)
    def test_13_legacy_migration(self):
        original=db.DB
        with tempfile.TemporaryDirectory() as tmp:
            try:
                db.DB=Path(tmp)/"legacy.db"
                db._init_legacy()
                old=db.query("SELECT * FROM expenses ORDER BY id").to_dict("records")
                db.init()
                self.assertEqual(len(db.owners_df()),100)
                preserved=db.query("SELECT e.* FROM expenses e JOIN trips t ON t.id=e.trip_id WHERE t.owner_id='FO-001' ORDER BY e.id").to_dict("records")
                self.assertEqual(old,preserved)
            finally:db.DB=original
    def test_14_proof_validation(self):
        from proofs import validate_documents
        for filename,body in [("unsupported.exe",b"malware"),("wrong.png",b"not a png"),("empty.txt",b"")]:
            with self.assertRaises(ValueError):validate_documents([(filename,body)])
        self.assertEqual(validate_documents([("proof.pdf",b"%PDF-1.4\n")])[0][1],"application/pdf")
        self.assertEqual(validate_documents([("clip.mp4",b"\x00\x00\x00\x18ftypmp42")])[0][1],"video/mp4")
    def test_10_optional_ocr_qr(self):
        import shutil
        if shutil.which("tesseract"):
            im=Image.new("RGB",(800,260),"white");d=ImageDraw.Draw(im)
            font=ImageFont.truetype("DejaVuSans.ttf",30)
            d.text((15,15),"DEMO AUTO CARE\nInvoice: D-1234\nTotal: INR 8500.00",font=font,fill="black")
            b=io.BytesIO();im.save(b,format="PNG")
            o=ai.extract_document(b.getvalue())
            self.assertEqual(o["source"],"Local OCR");self.assertEqual(o["amount"],8500)
        try:import cv2
        except ImportError:return
        a=cv2.QRCodeEncoder_create().encode("upi://pay?pa=merchant01@demo&am=8500&cu=INR")
        im=Image.fromarray(a).resize((300,300),Image.Resampling.NEAREST);b=io.BytesIO();im.save(b,format="PNG")
        self.assertEqual(ai.decode_qr(b.getvalue())[0],"merchant01@demo")

if __name__=="__main__":unittest.main()
