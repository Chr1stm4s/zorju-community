"""Compact appearance recipes. Only numeric choices are persisted, never model output or prompts."""
import json,re,threading
import work

ROOM=dict(theme='honey sakura ocean forest midnight lavender',
          view='garden blossoms sea mountains city stars',
          floor='planks tiles parquet',decor='vines lanterns pennants fairy_lights')
PERSON=dict(hair='short bun bob curls twin_buns ponytail',
            tint='black chocolate chestnut honey silver pink blue',
            skin='porcelain peach tan amber brown deep',
            accessory='none glasses cap flower headphones cat_ears beret',
            outfit='tee overalls hoodie sailor cardigan',look='teal blue orange purple yellow red sky pink')
FIELDS={'room':ROOM,'person':PERSON}
def valid(kind,data):
    spec=FIELDS[kind]
    return isinstance(data,dict) and data.keys()==spec.keys() and all(
        type(data[k]) is int and 0<=data[k]<len(values.split()) for k,values in spec.items())

def remember(office,kind,recipe,person_id=None):
    if kind=='room':
        office.set('roomStyle',recipe)
    else:
        saved=office.get('wardrobe',{})
        saved[str(person_id)]={k:v for k,v in recipe.items() if k!='look'}
        office.set('wardrobe',saved)
        office.sql('UPDATE people SET look=? WHERE id=?',str(recipe['look']),person_id)

def save(office,msg):
    kind=msg.get('kind')
    data=msg.get('recipe')
    key=msg.get('id')
    with office.lock:
        if (kind not in ('room','person') or not valid(kind,data) or
            (kind=='person' and (type(key) is not int or not any(p['id']==key for p in office.people())))):
            return office.emit('styleError',text='ไม่พบพนักงานหรือรูปแบบนี้ ลองเลือกใหม่')
        office.db.execute('SAVEPOINT style')
        try:
            remember(office,kind,data,key)
            if kind=='person':
                import life
                life.mood(office,key,msg.get('mode','manual'))
        except Exception:
            office.db.execute('ROLLBACK TO style')
            office.emit('styleError',text='บันทึกไม่ได้ ลองอีกครั้ง')
            return
        finally:office.db.execute('RELEASE style')
        office.state()
        office.emit('styled')

def smallest(models):
    def score(name):
        match=re.search(r'(\d+(?:\.\d+)?)([bm])\b',name,re.I)
        if match:return float(match[1])*(1 if match[2].lower()=='b' else .001)
        return float('inf')
    return min(models,key=score,default='')

# Explicit details beat a small language model's guesses. Leave room for creative choices.
TERMS={
 'theme':('บ้านไม้|โทนไม้','ซากุระ|โทนชมพู','ริมทะเล|ชายหาด','บ้านในป่า|โทนป่า','เมืองยามค่ำ|ห้องกลางคืน|โทนกลางคืน','ดวงดาว|โทนม่วง'),
 'hair':('ผมสั้น','ผมมวย|มวยสูง','บ๊อบ|ผมบอบ','ผมหยิก|ผมลอน','ผมแกละ|แกละคู่|มัดแกละ|สองจุก','หางม้า'),
 'tint':tuple('ผม(?:สี)?'+c for c in ('ดำ','น้ำตาล','เกาลัด','ทอง','เงิน','ชมพู','น้ำเงิน')),
 'accessory':('ไม่ใส่เครื่องประดับ|ไม่เอาเครื่องประดับ','แว่น','หมวกแก๊ป','กิ๊บดอกไม้','หูฟัง','หูแมว','เบเรต์'),
 'outfit':('เสื้อยืด','เอี๊ยม','ฮู้ด|ฮูด','กะลาสี','คาร์ดิแกน'),
 'look':tuple('(?:เสื้อ|ชุด|ฮู้ด|ฮูด|เอี๊ยม)(?:สี)?'+c for c in ('เขียว','น้ำเงิน','ส้ม','ม่วง','เหลือง','แดง','ฟ้า','ชมพู')),
 'view':('วิวสวน','วิวซากุระ','วิวทะเล|ริมทะเล','วิวภูเขา|ทิวเขา','วิวเมือง|ตึกในเมือง','ทางช้างเผือก|ท้องฟ้าเต็มไปด้วยดาว'),
 'floor':('พื้นไม้กระดาน','กระเบื้อง','ไม้สลับลาย'),
 'decor':('เถาไม้|เถาวัลย์','โคมกระดาษ','ธงผ้า','สายไฟดาว|ไฟระยิบ|ไฟประดับ')
}
def explicit(kind,brief,current,result):
    if kind=='person' and 'ผิว' not in brief and 'skin' not in brief.lower():
        result['skin']=current['skin']
    for key,patterns in TERMS.items():
        if key not in result:continue
        for index,pattern in enumerate(patterns):
            match=re.search(pattern,brief)
            if match and not re.search(r'(?:ไม่|ไม่ใส่|ไม่เอา|ไม่มี|ไม่ต้องการ) *$',brief[:match.start()]):
                result[key]=index
                break
    return result

def offline(kind,brief,current):
    recipe=explicit(kind,brief,current,current.copy())
    if kind=='room' and recipe['theme']!=current['theme']:
        theme=recipe['theme']
        base=dict(theme=theme,view=theme,floor=[0,1,0,2,1,2][theme],decor=[0,1,2,0,3,3][theme])
        recipe=explicit(kind,brief,current,base)
    if recipe==current:raise work.Blocked('ยังไม่เจอส่วนที่ต้องเปลี่ยน ลองใช้คำตามรายการ หรือเลือกแบบเองได้เลย')
    return recipe

def suggest(model,kind,brief,current):
    if not model or model not in work.models():raise work.Blocked('ยังไม่มีสมองในเครื่อง')
    work.check_queue(work.OLLAMA)
    fields=FIELDS[kind]
    choices={k:words.split() for k,words in fields.items()}
    schema={'type':'object','properties':{k:{'type':'string','enum':v} for k,v in choices.items()},
            'required':list(choices),'additionalProperties':False}
    start={k:v[current[k]] for k,v in choices.items()}
    system=('Style a 3D '+kind+' according to the user, who may write in Thai. Choose one value per field. '
            'Preserve unspecified traits when asked for a single change. Never infer skin color. '
            'Allowed options '+json.dumps(choices)+' Current '+json.dumps(start))
    body=dict(model=model,think=False,stream=False,keep_alive='1m',format=schema,
              options=dict(num_ctx=1536,num_predict=120,temperature=.25),
              messages=[dict(role='system',content=system),dict(role='user',content=brief)])
    response=work.api(work.OLLAMA+'/api/chat',body,timeout=45)
    result=json.loads(response['message']['content'])
    if not isinstance(result,dict) or result.keys()!=choices.keys():raise ValueError()
    indices={k:v.index(result[k]) for k,v in choices.items()}
    return explicit(kind,brief,current,indices)

class Stylist:
    def __init__(self,office):
        self.office=office
        self.lock=threading.Lock()

    def start(self,msg):
        kind,brief,current,token=(msg.get(k) for k in ('kind','brief','recipe','token'))
        def answer(**data):self.office.emit('suggestion',token=token,**data)
        if (kind not in ('room','person') or not valid(kind,current) or type(token) is not int
            or not isinstance(brief,str) or not 1<=len(brief.strip())<=180):
            return answer(error='ลองอธิบายสไตล์สั้น ๆ อีกครั้ง')
        if not self.lock.acquire(False):return answer(error='กำลังออกแบบอยู่ ลองอีกครั้งสักครู่')
        def run():
            try:
                model=smallest(self.office.available)
                recipe=suggest(model,kind,brief,current) if model else offline(kind,brief,current)
                if not self.office.stop.is_set():answer(recipe=recipe,model=model)
            except work.Blocked as e:answer(error=str(e))
            except Exception:answer(error='สมองในเครื่องยังออกแบบไม่ได้ ลองสุ่มหรือเลือกเองได้เลย')
            finally:self.lock.release()
        threading.Thread(target=run,daemon=True).start()
