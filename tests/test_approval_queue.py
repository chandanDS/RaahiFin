"""Regression checks for approval status counts, amounts, and actual UI binding."""
import ast
import unittest
from contextlib import nullcontext
from pathlib import Path

import pandas as pd
import approval_queue as aq

ROOT=Path(__file__).resolve().parents[1]


class ApprovalQueueTests(unittest.TestCase):
    def setUp(self):
        self.requests=pd.DataFrame([
            ("A","Pending",900,75),("B","Held",1200,25),
            ("C","Approved",2500,60),("D","Approved",500,10),
            ("E","Rejected",1700,80)
        ],columns=["id","status","amount","risk"])
        self.requests["created_at"]="2026-12-01"
        self.payments=pd.DataFrame([
            ("C","Simulated settled",2000),("D","Simulated settled",500),
            ("E","Failed",1700),("UNRELATED","Simulated settled",900000)
        ],columns=["request_id","status","amount"])
        self.claims=self.requests.rename(columns={"id":"expense_id"}).copy()

    def test_status_counts_and_filtered_request_metrics(self):
        self.assertEqual(aq.queue_counts(self.requests),{"All":5,"Open":2,"Approved":2,"Rejected":1})
        targets={
            "Open":({"A","B"},2100,1,0),
            "Approved":({"C","D"},3000,1,2500),
            "Rejected":({"E"},1700,1,0),
            "All":({"A","B","C","D","E"},6800,3,2500),
        }
        for stage,(ids,requested,high_risk,settled) in targets.items():
            with self.subTest(stage=stage):
                rows=aq.queue_view(self.requests,stage)
                self.assertEqual(set(rows.id),ids)
                self.assertEqual(aq.emergency_summary(rows,self.payments),dict(count=len(ids),requested=requested,high_risk=high_risk,settled=settled))
        self.assertEqual(len(self.requests),5)
        with self.assertRaises(ValueError): aq.queue_view(self.requests,"invalid")

    def test_claim_metrics_follow_status(self):
        for stage,expected in {"Open":(2,2100,0),"Approved":(2,3000,3000),"Rejected":(1,1700,0),"All":(5,6800,3000)}.items():
            with self.subTest(stage=stage):
                self.assertEqual(tuple(aq.reimbursement_summary(aq.queue_view(self.claims,stage)).values()),expected)

    def test_empty_and_changed_decision(self):
        empty=self.requests.iloc[:0]
        self.assertEqual(aq.emergency_summary(aq.queue_view(empty,"Open"),self.payments),dict(count=0,requested=0,high_risk=0,settled=0))
        self.assertEqual(aq.reimbursement_summary(self.claims.iloc[:0]),dict(count=0,claimed=0,reimbursed=0))
        changed=self.requests.copy()
        changed.loc[changed.id.eq("A"),"status"]="Approved"
        self.assertEqual(aq.queue_counts(changed),{"All":5,"Open":1,"Approved":3,"Rejected":1})
        self.assertEqual(aq.emergency_summary(aq.queue_view(changed,"Open"),self.payments)["requested"],1200)

    def test_actual_ui_uses_selected_queue_for_metrics_and_table(self):
        # Execute the actual app functions with a minimal UI recorder. Stop
        # after rendering the table: no review form or payment action is run.
        names={"approval_center","reimbursement_center","approval_queue_breakdown"}
        source=ast.parse((ROOT/"app.py").read_text())
        code=compile(ast.Module(body=[node for node in source.body if isinstance(node,ast.FunctionDef) and node.name in names],type_ignores=[]),str(ROOT/"app.py"),"exec")

        class TableRendered(Exception): pass
        class UI:
            def __init__(self,stage): self.stage=stage;self.markup=[];self.messages=[]
            def container(self,*args,**kw): return nullcontext()
            def columns(self,sizes): return [nullcontext() for _ in sizes]
            def segmented_control(self,*args,**kw): return self.stage
            def selectbox(self,label,options,**kw): return self.stage if label=="Reimbursement status" else options[0]
            def markdown(self,value,**kw): self.markup.append(value)
            def info(self,message): self.messages.append(message)

        for stage in aq.QUEUE_STAGES:
            for emergency in (True,False):
                with self.subTest(stage=stage,emergency=emergency):
                    ui=UI(stage);metrics=[];tables=[]
                    def table(frame,*args,**kwargs):
                        tables.append(frame)
                        raise TableRendered
                    ns=dict(aq=aq,st=ui,requests=self.requests,payments=self.payments,reimbursements=self.claims,
                            page_heading=lambda *args: None,metric_row=metrics.extend,money=lambda x:float(x),
                            esc=str,risk_level=lambda x:"High" if x>=60 else "Review",table=table)
                    exec(code,ns)
                    with self.assertRaises(TableRendered):
                        ns["approval_center" if emergency else "reimbursement_center"]()
                    rows=aq.queue_view(self.requests if emergency else self.claims,stage)
                    ident="id" if emergency else "expense_id"
                    self.assertEqual(set(tables[0][ident]),set(rows[ident]))
                    self.assertEqual(metrics[0][0],stage+(" requests" if emergency else " claims"))
                    self.assertEqual(metrics[0][1],len(rows))
                    self.assertEqual(metrics[1][1],rows.amount.sum())
                    self.assertIn('queue-current',ui.markup[0])
                    self.assertIn(f'<b>{stage}</b><strong>{len(rows):,}</strong>',ui.markup[0])
                    self.assertEqual(metrics[-1][1],(aq.emergency_summary(rows,self.payments)["settled"] if emergency else aq.reimbursement_summary(rows)["reimbursed"]))

if __name__=="__main__": unittest.main()
