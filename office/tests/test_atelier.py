import json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch,Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import atelier,engine,work

room=dict(theme=1,view=1,floor=1,decor=1)
person=dict(hair=2,tint=2,skin=2,accessory=2,outfit=2,look=2)
class StyleTest(unittest.TestCase):
    def test_strict_choices(self):
        self.assertTrue(atelier.valid('person',person))
        for bad in [None,{},dict(room,decor=True),dict(room,theme=-1),dict(room,theme=6),
                    dict(room,view='sea'),dict(room,model='ignored')]:
            self.assertFalse(atelier.valid('room',bad))

    def test_no_model_needed(self):
        self.assertEqual(atelier.offline('room','บ้านไม้ วิวเมือง ไฟประดับ',room),
                         dict(theme=0,view=4,floor=0,decor=3))
        self.assertEqual(atelier.offline('person','ผมสีชมพูมัดแกละสองข้าง ใส่หูฟัง เสื้อฮู้ดสีม่วง',person),
                         dict(hair=4,tint=5,skin=2,accessory=4,outfit=2,look=3))

    def test_stays_local(self):
        with patch.object(work,'api') as api,patch.object(work,'models',return_value=['local:3b']):
            with self.assertRaises(work.Blocked):atelier.suggest('remote:7b','room','test',room)
            api.assert_not_called()
        self.assertEqual(atelier.smallest(['a:12b','b:0.8b','c:3b']),'b:0.8b')

    def test_model_output_constrained(self):
        raw={k:v.split()[0] for k,v in atelier.PERSON.items()}
        with patch.object(work,'check_queue') as queue,patch.object(work,'models',return_value=['local']),patch.object(work,'api') as api:
            api.return_value={'message':dict(content=json.dumps(raw))}
            answer=atelier.suggest('local','person','หูฟัง ผมสีชมพู',person)
            queue.assert_called_once_with(work.OLLAMA)
            self.assertEqual(answer['skin'],2)
            self.assertEqual(answer['accessory'],4)
            self.assertEqual(answer['tint'],5)
            for key in ['hair','unrelated']:
                api.return_value={'message':dict(content=json.dumps(dict(raw,**{key:'unknown'})))}
                with self.assertRaises(ValueError):atelier.suggest('local','person','test',person)

    def test_save_reopen_and_legacy_profiles(self):
        with tempfile.TemporaryDirectory() as path:
            db=engine.Office(Path(path),Mock())
            db.state=Mock()
            db.sql("INSERT INTO people(name,look,skill,model) VALUES('A','0','design','test:1b')")
            db.sql("INSERT INTO people(name,look,skill) VALUES('B','1','art')")
            db.sql("INSERT INTO jobs(staff,brief,state) VALUES('A','sample','run')")
            before=db.jobs()
            for invalid in (dict(id=1,recipe=dict(person,tint=8)),dict(id=5,recipe=person)):
                db.dispatch(dict(op='styleSave',kind='person',**invalid))
            self.assertIsNone(db.get('wardrobe'))
            db.dispatch(dict(op='styleSave',kind='person',id=1,recipe=person))
            db.dispatch(dict(op='styleSave',kind='room',recipe=room))
            db.db.close()
            db=engine.Office(Path(path),Mock())
            try:
                self.assertEqual(room,db.get('roomStyle'))
                self.assertEqual(db.get('wardrobe')['1']['hair'],2)
                self.assertEqual(db.people()[0]['model'],'test:1b')
                self.assertEqual(db.people()[1]['look'],'1')
                self.assertEqual([j['brief'] for j in db.jobs()],[j['brief'] for j in before])
            finally:db.db.close()
