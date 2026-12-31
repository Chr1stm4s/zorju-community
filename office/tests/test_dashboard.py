"""Exercise plan validation, flexible staffing and a real two-pass aggregate."""
import sys,tempfile,unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import engine,brain,work,workshop,data_board,staffing

class BoardTests(unittest.TestCase):
    rows=[['Area','Amount','Year'],['A','2.01','2024'],['B','-1','2025'],['A','0.10','2025']]

    def test_roles_not_per_output(self):
        members=[dict(name='A',role='รวมเล่ม')]
        solo=staffing.validate(dict(members=members,reviewer='A'),['A','B'],'A')
        self.assertEqual(set(solo[0]),{'A'})
        pair=staffing.validate(dict(members=members,reviewer='B'),['A','B'],'A')
        self.assertEqual(set(pair[0]),{'A','B'})
        with self.assertRaises(ValueError):staffing.validate(dict(members=members,reviewer='C'),['A','B'],'A')

    def test_totals(self):
        s=dict(group='Area',measure='Amount',where={})
        for check in (False,True):
            self.assertEqual(data_board.totals(self.rows,s,check),{'A':(2,Decimal('2.11')),'B':(1,-1)})
            self.assertEqual(data_board.totals(self.rows,dict(s,where=dict(Year='2025')),check)['A'],(1,Decimal('0.1')))
        self.assertTrue(data_board.chronological(['v8.9.0','v8.10.0']))
        self.assertEqual(data_board.ordered({'v8.10.0':0,'v8.9.0':0},True),['v8.9.0','v8.10.0'])
        self.assertEqual(data_board.ordered(data_board.totals(self.rows,s),False),['A','B'])
        self.assertFalse(data_board.chronological(['Europe','Asia']))
        self.assertFalse(data_board.chronological(['2025','2024']))

    def test_compare_scopes_and_metrics(self):
        rows=[['Store','Date','Amount','Units'],['B','Mar','4','1'],['A','Jan','5','2']]
        goal='เทียบ Amount ตาม Store ของ Jan กับ Mar และจัดอันดับ Date ตาม Units'
        options=data_board.scopes(rows,goal)
        pairs=data_board.explicit_pairs(goal,data_board.schema(rows),options)
        self.assertEqual(len(pairs),3)
        steps=[dict(group='Store',measure='Amount',where={'Date':month}) for month in ['Jan','Mar']]
        steps.append(dict(group='Date',measure='Units',where={}))
        data_board.check_pairs(steps,pairs,options)
        with self.assertRaises(ValueError):data_board.check_pairs(steps[1:],pairs,options)
        steps[0]['measure']='Units'
        with self.assertRaises(ValueError):data_board.check_pairs(steps,pairs,options)

    def test_invalid_plans(self):
        view=dict(who='A',title='ยอดรวม',group='Area',sum='Amount')
        for invalid in [dict(sum='Area'),dict(group='wrong'),dict(who='B'),
                        dict(filters=[dict(column='unknown',value='a')]),dict(filters=['x'])]:
            with self.assertRaises(ValueError):
                data_board.normalize(dict(title='ทดสอบ',designer='A',views=[view|invalid]),['A'],data_board.schema(self.rows))
        with self.assertRaises(work.Blocked):data_board.plan_schema(dict(a=dict(numeric=False)),['A'])

    def test_escaped_output(self):
        rows=[self.rows[0],['=1+1','5','2026']]
        s=dict(group='Area',measure='Amount',where={},task='<script>alert(1)</script>')
        self.assertIn("'=1+1",data_board.export(rows,s).decode('utf-8-sig'))
        html=data_board.page('title','data.csv',1,[(s,data_board.totals(rows,s))])
        self.assertTrue(workshop.static(html))
        self.assertNotIn('<script>',html)

    def test_board_job_and_changed_input(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            src=root/'samples.csv'
            src.write_text('Area,Amount,Year\nA,30,2022\nB,12,2022\nA,15,2023\n',encoding='utf8')
            o=engine.Office(root,lambda *a,**kw:None)
            try:
                o.available=['test']
                o.configure(dict(owner='เจ้าของ',model='test',first='A',roots=str(root)))
                o.hire('B')
                o.hire('C')
                o.say('ทุกคน ทำแดชบอร์ดจาก samples.csv รวม Amount ตาม Area และ Year')
                def ask(model,system,data,*args,**kwargs):
                    if '"members"' in system:return dict(members=[dict(name='A',role='วิเคราะห์')],reviewer='C')
                    if '"views"' in system:return dict(title='งาน',designer='A',views=[
                        dict(title=g,group=g,sum='Amount',who='A',filters=[]) for g in ['Year']])
                    if 'ออกแบบกราฟที่ขาด' in system:
                        self.assertEqual(args[1]['properties']['group']['enum'],['Area'])
                        return dict(title='ยอดพื้นที่',group='Area',sum='Amount',who='A',scope='ALL')
                    if '"complete"' in system:return dict(complete=True)
                    if '"mode"' in system:return dict(mode='change')
                    return dict(order=[2,1],title='สรุป')
                with patch.object(work,'ask',side_effect=ask):
                    o.sql("UPDATE jobs SET state='run'")
                    o.execute(o.job())
                    self.assertEqual(o.job()['state'],'done',o.job()['detail'])
                    d=brain.read(o,o.job())
                    self.assertEqual(set(x['reviewer'] for x in d['done'].values()),{'C'})
                    self.assertEqual([s.get('mode') for s in d['steps']],['change','largest',None])
                    self.assertEqual(len(brain.files(o,o.job())),3)
                    self.assertTrue(workshop.static((o.output/o.job()['file']).read_text(encoding='utf8')))
                    src.write_text(src.read_text().replace('30','60'),encoding='utf8')
                    o.sql("UPDATE jobs SET state='run'")
                    o.execute(o.job())
                    self.assertEqual(o.job()['state'],'blocked')
            finally:o.db.close()
