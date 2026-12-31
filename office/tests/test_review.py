import json,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import quality,witness,forge,office_flow,lab

class Mapping(unittest.TestCase):
    goal='จัดข้อมูลแต่ละรายการคั่นด้วยจุลภาค ลบขีดล่างแล้วเก็บสามตัวแรก ส่งเฉพาะผล คั่นด้วยจุลภาคไม่เว้นวรรค'
    plan={'exact':True,'steps':[{'op':'remove','value':'_','quote':'ลบขีดล่าง'},{'op':'first','value':'3','quote':'สามตัวแรก'}]}
    def test_witness_must_use_quoted_owner_rules(self):
        fn=witness.compile_map(self.goal,self.plan)
        self.assertEqual(fn('12345'),'123')
        self.assertEqual(fn('x_1_9V'),'x19')
        self.assertIsNone(witness.compile_map(self.goal,dict(self.plan,exact=False)))
        for invalid in [dict(op='last',value=3,quote='สามตัวแรก'),dict(op='first',value=6,quote='สามตัวแรก'),
                        dict(op='remove',value='-',quote='ลบขีดล่าง'),dict(op='script',value='x',quote='ลบขีดล่าง'),
                        dict(op='remove',value='-',quote='ลบขีดกลาง')]:
            self.assertIsNone(witness.compile_map(self.goal,dict(exact=True,steps=[invalid])))
    def test_witness_cannot_see_expected_or_source(self):
        def answer(system,data,tokens):
            self.assertIn(witness.SYSTEM,system)
            self.assertEqual(json.loads(data),{'requirement':self.goal})
            return self.plan
        samples=[dict(input=x,expected=y) for x,y in [('abcd','abd'),('UB_VV','UBV'),('','')]]
        source="function run(x){return x.split(',').map(i=>i.trim().split('_').join('').slice(0,3)).join(',')}"
        from unittest.mock import patch
        with patch.object(witness,'explicit',return_value=None):
            cases,notes=quality.dispute(self.goal,samples,source,answer)
        self.assertEqual(cases[0]['expected'],'abc')
        self.assertEqual(len(notes),1)
        self.assertGreater(forge.check(source,cases),3)
        self.assertEqual(samples[0]['expected'],'abd')
    def test_non_parcel_independent_operator_check(self):
        goal='รับข้อมูลแต่ละตัวคั่นด้วยจุลภาค เก็บสองตัวท้าย แล้วเปลี่ยนเป็นตัวพิมพ์ใหญ่ คั่นด้วยจุลภาคไม่เว้นวรรค'
        plan=witness.explicit(goal)
        self.assertEqual(witness.compile_map(goal,plan)('ghj7'),'J7')
        self.assertIsNone(witness.explicit('ห้ามลบขีดกลางแล้วเก็บสามตัวท้าย'))
        self.assertIsNone(witness.explicit('ลบสามตัวท้าย'))
    def test_reconcile_packaged_regression(self):
        goal='รับแต่ละรหัสคั่นด้วยจุลภาค ลบขีดกลางในรหัสแล้วเหลือเฉพาะสี่ตัวท้าย คั่นผลด้วยจุลภาคไม่เว้นวรรค'
        tests=[dict(input=x,expected=y) for x,y in [('A1234,B56789,123','234,6789,123'),('ABCD,EFGH,12345678','ABCD,EFGH,78'),('12345,67890,ABCDEF','345,890,CDEF'),('','')]]
        code="function run(x){return x.split(',').map(i=>i.trim().replace(/-/g,'').slice(-4)).join(',')}"
        checked,changes=quality.dispute(goal,tests,code,lambda *a:self.fail('unnecessary extra model call'))
        self.assertEqual(len(changes),3)
        self.assertGreater(forge.check(code,checked),4)
    def test_keep_correct_single_item_implementation(self):
        cases=quality.item_tests(self.goal,[dict(input='abcdef',expected='abc'),dict(input='xy_P',expected='xyP'),dict(input='',expected='')])
        old=dict(source="function run(input){return input.replace(/_/g,'').slice(0,3)}")
        with self.assertRaises(lab.Invalid):forge.check(old['source'],cases)
        fresh=quality.mapping(self.goal,old,cases)
        self.assertEqual(len(cases),forge.check(fresh['source'],cases))
        self.assertIsNone(quality.mapping(self.goal+' แล้วเอารายการซ้ำออก',old,cases))
    def test_private_input_kept_out_of_program_goal(self):
        data='abc, Xy_Z'
        self.assertEqual(office_flow.purpose('ตัดท้ายผิด '+data,self.goal+' จากรายการ '+data,data),self.goal)
        self.assertIsNone(quality.contract(self.goal))
if __name__=='__main__':unittest.main()
