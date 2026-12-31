import json,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import quality,forge,lab,work
class Quality(unittest.TestCase):
    def test_disputed_reference_checked_blind(self):
        goal='นับจำนวนครั้งที่พบข้อความ example ในข้อความ นับแบบข้อความย่อย ไม่สนใจตัวพิมพ์เล็กใหญ่'
        old=[dict(input='Hello hello HELLO',expected='3'),dict(input='Example example EXAMPLE',expected='3'),dict(input='Other',expected='1')]
        tests,wrong=quality.audit(goal,old)
        self.assertEqual(len(wrong),2)
        self.assertEqual(tests[0]['expected'],'0')
        self.assertEqual(forge.check("function run(input){return String((input.match(/example/gi)||[]).length)}",tests),8)
    def test_blind_judge_does_not_see_answers(self):
        tests=[dict(input='hello',expected='HELLO'),dict(input='a',expected='a'),dict(input='z',expected='Z')]
        def verify(spec,data,num):
            self.assertEqual(json.loads(data),{'requirement':'uppercase','input':'a'})
            return dict(certain=True,expected='A')
        checked,notes=quality.dispute('uppercase',tests,'function run(x){return x.toUpperCase()}',verify)
        self.assertEqual(len(notes),1)
        self.assertEqual(checked[1]['expected'],'A')
        with self.assertRaises(work.Blocked):quality.dispute('uppercase',tests,'function run(x){return x.toUpperCase()}',lambda *a:dict(certain=False))
    def test_blind_disagreement_does_not_change_good_tests(self):
        cases=[dict(input='a',expected='A'),dict(input='b',expected='B'),dict(input='c',expected='C')]
        checked,notes=quality.dispute('uppercase',cases,'function run(x){return x}',lambda s,d,n:dict(certain=True,expected=json.loads(d)['input'].upper()))
        self.assertFalse(notes)
        self.assertEqual(checked,cases)
        with self.assertRaises(lab.Invalid):forge.check('function run(x){return x}',checked)
    def test_mixed_case_adversarial_coverage(self):
        goal='เอารายการซ้ำออก เปลี่ยนเป็นตัวพิมพ์ใหญ่ ตัดช่องว่าง คงลำดับเดิม คั่นด้วยจุลภาค'
        cases=[dict(input='A',expected='A'),dict(input='B',expected='B'),dict(input='',expected='')]
        tests,_=quality.audit(goal,cases)
        self.assertTrue(any('สมุด' in t['input'] for t in tests))
        with self.assertRaises(lab.Invalid):forge.check('function run(input){return input}',tests)
if __name__=='__main__':unittest.main()
