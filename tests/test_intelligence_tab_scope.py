"""Execute the actual Phase 2 orchestration with a minimal UI context recorder.

This verifies control placement and dataset routing without requiring Streamlit.
The separate AppTest suite exercises the complete UI on a Streamlit installation.
"""
import ast
from contextlib import contextmanager
from pathlib import Path
import sys
import unittest

import pandas as pd
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import intelligence as ai

ROOT=Path(__file__).resolve().parents[1]
TREE=ast.parse((ROOT/"app.py").read_text(encoding="utf-8"))
SCOPE_RENDERER=next(x for x in TREE.body if isinstance(x,ast.FunctionDef) and x.name=="financial_analytics_workspace")
PHASE_RENDERER=next(x for x in TREE.body if isinstance(x,ast.With) and isinstance(x.items[0].context_expr,ast.Name) and x.items[0].context_expr.id=="phase2")
PHASE_CODE=compile(ast.Module(body=[SCOPE_RENDERER,PHASE_RENDERER],type_ignores=[]),str(ROOT/"app.py"),"exec")


class ContextRecorder:
    def __init__(self,mode,choice):
        self.mode=mode
        self.choice=choice
        self.path=[]
        self.controls=[]
        self.labels=[]

    @contextmanager
    def enter(self,label):
        self.path.append(label)
        try:yield
        finally:self.path.pop()

    def container(self,**kwargs):
        return self.enter(kwargs.get("key","container"))

    def tabs(self,labels):
        self.labels=list(labels)
        return [self.enter(label) for label in labels]

    def columns(self,weights):
        return [self.enter(f"column {i}") for i,_ in enumerate(weights)]

    def segmented_control(self,label,options,**kwargs):
        self.controls.append((kwargs["key"],tuple(self.path)))
        assert self.mode in options
        return self.mode

    def selectbox(self,label,options,**kwargs):
        self.controls.append((kwargs["key"],tuple(self.path)))
        value=self.choice if self.choice is not None else options[0]
        assert value in options
        return value

    def markdown(self,*args,**kwargs):pass
    def caption(self,*args,**kwargs):pass


class IntelligenceTabScopeTests(unittest.TestCase):
    def setUp(self):
        self.trips=pd.DataFrame([
            ("T1","V1","D1","Completed"),("T2","V2","D2","Active"),("T3","V1","D2","Completed")
        ],columns=["id","vehicle_id","driver_id","status"])
        self.expenses=pd.DataFrame([("T1","M1"),("T2","M2"),("T3","M3")],columns=["trip_id","merchant_id"])
        self.requests=self.expenses.copy()
        self.vehicles=pd.DataFrame([("V1","KA 01 AA 1001","Truck"),("V2","KA 02 AA 1002","Trailer")],columns=["id","plate","kind"])
        self.drivers=pd.DataFrame([("D1","Ramesh"),("D2","Manoj"),("D3","Prakash")],columns=["id","name"])
        self.merchants=pd.DataFrame({"id":["M1","M2","M3"]})

    def run_phase(self,mode,choice=None,role="Transport Owner"):
        st=ContextRecorder(mode,choice)
        calls={}
        def record(name):
            def renderer(*args):calls[name]=(tuple(st.path),args)
            return renderer
        ns=dict(st=st,phase2=st.enter("phase2"),role=role,ai=ai,
                trips=self.trips,expenses=self.expenses,requests=self.requests,
                vehicles=self.vehicles,drivers=self.drivers,merchants=self.merchants,
                section=lambda *a,**k:None,esc=str,
                financial_overview=record("analytics"),fraud=record("fraud"),
                predictive_budget=record("budget"),merchant_intelligence=record("merchant"),
                driver_workspace=record("driver"))
        exec(PHASE_CODE,ns)
        return st,calls

    def test_scope_and_filter_location_for_every_selection(self):
        cases=[("All",None,{"T1","T2","T3"}),("Fleet details","All vehicles",{"T1","T2","T3"}),
               ("Fleet details","V1",{"T1","T3"}),("Driver details","All drivers",{"T1","T2","T3"}),
               ("Driver details","D2",{"T2","T3"}),("Driver details","D3",set())]
        for mode,choice,expected in cases:
            with self.subTest(mode=mode,choice=choice):
                st,calls=self.run_phase(mode,choice)
                self.assertEqual(st.labels,["Financial analytics","Fraud & anomalies","Predictive budgeting","Merchant intelligence"])
                for _,path in st.controls:
                    self.assertIn("Financial analytics",path)
                    self.assertIn("intelligence_scope",path)
                    self.assertNotIn("Fraud & anomalies",path)
                    self.assertNotIn("Predictive budgeting",path)
                    self.assertNotIn("Merchant intelligence",path)
                path,args=calls["analytics"]
                self.assertIn("Financial analytics",path)
                self.assertEqual(set(args[0].id),expected)
                self.assertEqual(set(args[1].trip_id),expected)
                self.assertEqual(set(args[2].trip_id),expected)
                self.assertEqual(args[3],mode)
                # Other views always receive the full owner-scoped frames,
                # even when the selected driver has no trip history.
                path,args=calls["fraud"]
                self.assertIn("Fraud & anomalies",path)
                for actual,original in zip(args,(self.trips,self.expenses,self.requests,self.trips,self.expenses)):
                    self.assertIs(actual,original)
                path,args=calls["budget"]
                self.assertIn("Predictive budgeting",path)
                self.assertIs(args[0],self.trips)
                self.assertEqual(args[1:],("All vehicles and drivers","all"))
                path,args=calls["merchant"]
                self.assertIn("Merchant intelligence",path)
                for actual,original in zip(args,(self.merchants,self.expenses,self.requests)):
                    self.assertIs(actual,original)

    def test_driver_never_sees_owner_intelligence_filter(self):
        st,calls=self.run_phase("All",role="Driver")
        self.assertEqual(list(calls),["driver"])
        self.assertFalse(st.controls)
        self.assertFalse(st.labels)


if __name__=="__main__":unittest.main()
