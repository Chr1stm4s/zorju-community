"""Compatibility, selection, isolation and repair with the actual isolated language runtimes."""
import sys,json,tempfile,unittest,sqlite3
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import engine,lab,forge,languages,quality,work

class Languages(unittest.TestCase):
    def test_isolated(self):
        programs=[
            ('python','def run(x):\n    return str(sum(int(v)**2 for v in x.split(",")))','3,4','25'),
            ('python','import json\ndef run(s):\n    return json.loads(s)["name"]','{"name":"จิน"}','จิน'),
            ('lua','function run(s) local n=0 for v in lines(s) do if v:sub(1,1)=="!" then n=n+1 end end return tostring(n) end','aa\n!1\r\n!2','2'),
            ('lua','function run(x) return x:upper()..x:lower() end','ไทยAb','ไทยABไทยab'),
            ('lua','function run(x) return tostring(io or os or package or debug or load or require or python or string.dump) end','x','nil'),
            ('sql','SELECT value FROM items GROUP BY value ORDER BY COUNT(*) DESC,value LIMIT 1','pear,banana,banana,pear,tea','banana'),
            ('sql','SELECT count(*) FROM lines WHERE value LIKE "Z%"','Za\nb\nzc','2'),
            ('sql','SELECT :input','\' DROP TABLE items','\' DROP TABLE items'),
            ('javascript','function run(value){return value.toUpperCase()}','กAabc','กAABC')]
        for lang,code,sample,target in programs:
            with self.subTest(lang=lang,code=code):
                self.assertEqual(lab.run(code,[sample,sample],lang),[target,target])
    def test_restrict(self):
        for lang,code in [('ruby','puts 2'),('python','def run(x):\n    return open(x).read()'),
                ('python','import os\ndef run(x):\n    return os.getcwd()'),
                ('python','def run(x):\n    return x.__class__'),
                ('python','def run(x):\n    while True: pass'),
                ('lua','function run(v) while true do end end'),('lua','function run(x) return io.open(x) end'),
                ('lua','function run(x) return string.rep("x",500000000) end'),
                ('sql','DELETE FROM items'),('sql','SELECT 1; DROP TABLE items'),
                ('sql','SELECT name FROM sqlite_schema'),('sql',"SELECT load_extension('missing')"),
                ('sql','SELECT 1,2'),('sql','SELECT value FROM items'),
                ('sql','WITH RECURSIVE n(x) AS (VALUES(1) UNION ALL SELECT x+1 FROM n) SELECT sum(x) FROM n')]:
            with self.subTest(lang=lang,code=code),self.assertRaises(lab.Invalid):lab.run(code,['a,b'],lang)
    def test_not_locked_by_suggestion(self):
        self.assertEqual(languages.preference('จัดกลุ่มแล้วนับความถี่'),'sql')
        self.assertEqual(languages.preference('คำนวณค่าเฉลี่ย'),'python')
        self.assertEqual(languages.preference('กรองบรรทัดทีละบรรทัด'),'lua')
        self.assertEqual(languages.preference('อ่าน JSON แล้วหาคีย์ในข้อมูล'),'javascript')
        self.assertEqual(languages.explicit('เขียนโปรแกรมด้วยภาษาไพทอน อ่าน JSON'),'python')
        def choose(s,d,n):
            self.assertEqual(set(json.loads(d)['runtimes']),set(languages.NAMES))
            return dict(language='lua',source='function run(s) return s end')
        self.assertEqual(forge.authored('คำนวณรายการ',choose)['language'],'lua')
        for lang in ['python','go','javascript']:
            with self.assertRaises(lab.Invalid):
                forge.authored('ใช้ภาษา Python สำหรับงานนี้',lambda *a:dict(language=lang,source='function run(s) return s end'))
        with self.assertRaises(lab.Invalid):forge.authored('ทดลอง',lambda *a:dict(language='python',source='def run(x):\n return x}'))
    def test_owner_can_rule_out_a_language_or_suggest_alternatives(self):
        self.assertEqual(languages.options('เลือก Python หรือ Lua ก็ได้'),('python','lua'))
        self.assertEqual(languages.options('เลือกใช้ภาษา SQL กับไพทอน'),('sql','python'))
        self.assertEqual(languages.options('เขียนภาษาอะไรก็ได้ ยกเว้น JavaScript'),('python','sql','lua'))
        self.assertEqual(languages.options('ไม่เอา Lua และไม่เอา JS'),('python','sql'))
        self.assertEqual(languages.explicit('ใช้ Python หรือ Lua'),'')
        self.assertEqual(languages.explicit('อย่าใช้ python3 ขอให้ใช้ SQLite3'),'sql')
        self.assertEqual(set(languages.options('ไม่ต้องจำกัดแค่ JavaScript')),set(languages.NAMES))
        def bad(spec,data,budget):
            info=json.loads(data)
            self.assertNotIn('javascript',info['runtimes'])
            self.assertNotEqual(info['recommended'],'javascript')
            return dict(language='javascript',source='function run(x){return x}')
        with self.assertRaises(lab.Invalid):forge.authored('อ่าน JSON ห้ามใช้ JavaScript',bad)
    def test_choose_another_runtime_after_two_syntax_errors(self):
        class Team:
            brief='เขียนเครื่องมือคำนวณผลรวม เลือก Python หรือ Lua ก็ได้'
            tries=0
            reports=[]
            def report(self,who,message):self.reports.append(message)
            def ask(self,who,spec,data,budget):
                choices=json.loads(data)['runtimes']
                self.tries+=1
                if self.tries<3:
                    assert 'python' in choices
                    return dict(language='python',source='def run(x):\n  return x}')
                assert list(choices)==['lua']
                return dict(language='lua',source='function run(x) return x end')
        with tempfile.TemporaryDirectory() as tmp:
            team=Team()
            path,_=forge.produce(team,dict(tool='implement'),Path(tmp),'จิน',1)
            self.assertEqual(json.loads(path.read_text(encoding='utf8'))['language'],'lua')
            self.assertTrue(any('เปลี่ยนภาษา' in m for m in team.reports))
    def test_legacy_database_and_rollback(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            o=engine.Office(p,lambda *a,**k:None)
            name='เดิม'
            cases=[{'input':'a','expected':'A'}]
            old=o.shelf.install(dict(name=name,purpose='ใหญ่',source='function run(s){return s.toUpperCase()}'),cases,
                            'เอ',dict(id=1,rev=1),1,lambda:None)
            self.assertNotIn('language',o.shelf.read(old))
            o.db.execute('ALTER TABLE programs DROP COLUMN language')
            o.db.close()
            o=engine.Office(p,lambda *a,**k:None)
            try:
                self.assertEqual(o.shelf.use(name,'ab',lambda:None),'AB')
                current=o.shelf.install(dict(name=name,purpose='เล็ก',language='python',source='def run(s):\n    return s.lower()'),
                            [{'input':'A','expected':'a'}],'บี',dict(id=2,rev=1),1,lambda:None,True)
                self.assertEqual(o.shelf.use(name,'Ab',lambda:None),'ab')
                o.sql("UPDATE programs SET language='sql' WHERE version=2")
                self.assertRaises(work.Blocked,o.shelf.use,name,'Ab',lambda:None)
                o.sql("UPDATE programs SET language='python' WHERE version=2")
                (o.shelf.folder(current)/'source.py.txt').write_bytes(b'bad')
                self.assertRaises(work.Blocked,o.shelf.use,name,'Ab',lambda:None)
                o.shelf.switch(name,True)
                self.assertEqual(o.shelf.use(name,'ab',lambda:None),'AB')
            finally:o.db.close()
    def test_language_switch_during_repair(self):
        with tempfile.TemporaryDirectory() as tmp:
            o=engine.Office(Path(tmp),lambda *a,**k:None)
            o.available=['local-test'];o.configure(dict(first='พิม',owner='เจ้าของ',model='local-test'));o.hire('กานต์')
            def ask(model,spec,data,*a,**kw):
                if forge.TESTER in spec:return dict(cases=[dict(input=x,expected=x.upper()) for x in ['test','a','b']])
                if quality.JUDGE in spec:return dict(expected=json.loads(data)['input'].upper(),certain=True)
                if forge.AUTHOR in spec:
                    if 'error' not in json.loads(data):
                        return dict(language='sql',source='SELECT :input')
                    self.assertEqual(json.loads(data)['previous_language'],'sql')
                    return dict(language='python',source='def run(x):\n    return x.upper()')
                self.fail(spec[:80])
            try:
                with patch.object(work,'ask',ask):
                    o.say('พิม เขียนโปรแกรมชื่อ บัว สำหรับพิมพ์ใหญ่ ทดลองกับ rice')
                    j=o.jobs()[0]
                    o.sql("UPDATE jobs SET state='run' WHERE id=?",j['id'])
                    o.execute(j)
                self.assertEqual(o.jobs()[0]['state'],'done',o.jobs()[0])
                self.assertEqual(o.shelf.active('บัว')['language'],'python')
                self.assertEqual(o.shelf.use('บัว','mixed',lambda:None),'MIXED')
            finally:o.db.close()

    def test_lua_local_and_record_repair(self):
        source=r"""local function run(input)
    local t={}
    for line in input:gmatch('[\r\n]+') do
        if line:sub(1,1)=="X" then table.insert(t,line) end
    end
    return table.concat(t,',')
end"""
        cases=[dict(input='good\nX1\nX2',expected='X1,X2'),dict(input='XA',expected='XA')]
        with self.assertRaises(lab.Invalid):forge.check(source,cases,'lua')
        fixed=quality.line_iterator('เลือกทีละบรรทัด',dict(language='lua',source=source))
        self.assertEqual(forge.check(fixed['source'],cases,'lua'),2)
        self.assertIsNone(quality.line_iterator('นับตัวขึ้นบรรทัด',fixed))
    def test_repeated_answer_retires_only_failed_language(self):
        with tempfile.TemporaryDirectory() as tmp:
            o=engine.Office(Path(tmp),lambda *a,**k:None)
            o.available=['local-test'];o.configure(dict(first='นิด',owner='เจ้าของ',model='local-test'));o.hire('มิน')
            calls=[]
            def ask(model,spec,data,*a,**kw):
                if forge.TESTER in spec:return dict(cases=[dict(input=x,expected=x.upper()) for x in ['test','a','b']])
                if quality.JUDGE in spec:return dict(expected=json.loads(data)['input'].upper(),certain=True)
                if forge.AUTHOR in spec:
                    languages_in=json.loads(data)['runtimes']
                    calls.append(list(languages_in))
                    if 'lua' in languages_in:return dict(language='lua',source='function run(s) return s end')
                    return dict(language='python',source='def run(s):\n    return s.upper()')
                self.fail(spec[:80])
            try:
                with patch.object(work,'ask',ask):
                    o.say('นิด เขียนโปรแกรมชื่อ พลอย สำหรับพิมพ์ใหญ่ ทดลองกับ rice')
                    j=o.jobs()[0];o.sql("UPDATE jobs SET state='run' WHERE id=?",j['id'])
                    o.execute(j)
                self.assertEqual(o.jobs()[0]['state'],'done',o.jobs()[0])
                self.assertEqual(len(calls),3)
                self.assertNotIn('lua',calls[-1])
                self.assertEqual(o.shelf.active('พลอย')['language'],'python')
            finally:o.db.close()
