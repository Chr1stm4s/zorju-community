"""Independently describe a short list mapping; no code or proposed answers are supplied.
Only used to verify a disputed list example. Unknown operations defer to the blind judge.
"""
from __future__ import annotations
import json,re
import work

SYSTEM="""ตรวจตามกติกาของเจ้าของสำหรับประมวลผลข้อมูลทีละรายการ แยกจุลภาคและตัดช่องว่างหัวท้ายแต่ละรายการให้แล้ว ตอบ JSON เท่านั้น {"exact":true,"steps":[{"op":"...","value":"...","quote":"..."}]}
สิ่งที่ทำได้ เรียงตามที่เจ้าของสั่ง
- ถ้าให้ลบข้อความหรือสัญลักษณ์ทุกตำแหน่งใช้ remove ใส่สัญลักษณ์จริงใน value เช่น ขีดกลางคือ "-" ไม่ใช่ "_"
- เก็บ N ตัวแรกหรือด้านหน้าเท่านั้นใช้ first ใส่ตัวเลข N ใน value ได้สูงสุด N ตัว ถ้าสั้นกว่าให้คงไว้
- เก็บ N ตัวท้ายหรือด้านหลังเท่านั้นใช้ last ใส่ตัวเลข N ใน value ได้สูงสุด N ตัว ถ้าสั้นกว่าให้คงไว้
- เปลี่ยนพิมพ์ใหญ่ upper พิมพ์เล็ก lower กลับสตริง reverse ใส่ value เป็น ""
- ใส่ quote เป็นส่วนของคำสั่งเจ้าของที่รองรับขั้นนั้น ยกคำเดิมสั้น ๆ ห้ามเปลี่ยนตัวสะกด ใส่จำนวนหรือสัญลักษณ์ในคำที่ยกมาด้วยถ้ามี
ถ้าครบทุกขั้นให้ exact เป็น true ห้ามใส่ขั้นอื่นสำหรับการแยกรายการ การรวมรายการ หรือการคงค่าเดิมของรายการสั้น ถ้าขาดวิธีที่ต้องใช้จึงตั้ง exact เป็น false"""
THAI={'หนึ่ง':1,'สอง':2,'สาม':3,'สี่':4,'ห้า':5,'หก':6,'เจ็ด':7,'แปด':8,'เก้า':9,'สิบ':10}
SYMBOLS={'-':r'ขีดกลาง|ขีดคั่น|ยัติภังค์|เครื่องหมายลบ|hyphen|dash','_':r'ขีดล่าง|underscore',' ':r'ช่องว่าง|space',
    '.':r'จุด|dot','/':r'ทับ|slash','(':'วงเล็บเปิด',')':'วงเล็บปิด'}
SIGNS={'upper':'พิมพ์ใหญ่|uppercase','lower':'พิมพ์เล็ก|lowercase','first':'แรก|หน้า|ต้น|first','last':'ท้าย|สุดท้าย|last',
       'trim':'ช่องว่างหัวท้าย|trim|ตัดช่องว่างหน้า','reverse':'กลับลำดับ|ย้อนกลับ|กลับด้าน|reverse','remove':'ลบ|ตัด|เอา|ถอด|remove|strip'}
def compile_map(goal,plan):
    rows=plan.get('steps')
    if plan.get('exact') is not True or not isinstance(rows,list) or not 1<=len(rows)<=7:return
    steps=[]
    last=-1
    for spec in rows:
        if not isinstance(spec,dict):return
        op,value,q=spec.get('op'),spec.get('value'),spec.get('quote')
        if not isinstance(op,str) or op not in SIGNS or not isinstance(q,str) or not 1<=len(q)<=140 or q not in goal:return
        if not re.search(SIGNS[op],q,re.I) or re.search('ห้าม|ไม่ต้อง|อย่า|ยกเว้น|ไม่ให้',q):return
        if goal.index(q)<last:return
        last=goal.index(q)
        if op in ('first','last'):
            if type(value) is str and value.isdecimal():value=int(value)
            if type(value) is not int or not 1<=value<=500:return
            digits=[int(d) for d in re.findall(r'\d+',q)]
            if value not in digits and not any(n==value and k in q for k,n in THAI.items()):return
        elif op=='remove':
            if not isinstance(value,str) or not 1<=len(value)<=20:return
            if value not in q and not (value in SYMBOLS and re.search(SYMBOLS[value],q,re.I)):return
        else:value=None
        steps.append((op,value))
    def single(x):
        x=x.strip()
        for op,value in steps:
            if op=='first':x=x[:value]
            elif op=='last':x=x[-value:]
            elif op=='upper':x=x.upper()
            elif op=='lower':x=x.lower()
            elif op=='remove':x=x.replace(value,'')
            elif op=='trim':x=x.strip()
            elif op=='reverse':x=x[::-1]
        return x
    return single

def explicit(goal):
    """Independent fallback for unambiguous ordered operations with literal evidence.
    This describes checks only. Programs are still written by the local model."""
    if re.search('ยกเว้น|ห้าม|ไม่ต้อง|ไม่ให้|เพิ่ม|เติม|แทนที่|แปลงเป็นเลข|เฉพาะเลข|เฉพาะตัวเลข|ลบเลข|ลบตัว|ตัดเลข|กรอง|ข้าม|สลับ|ยาวกว่า|ขึ้นต้นด้วย|ลงท้ายด้วย|ปัด|เจาะจง|แทรก|เงื่อนไข|ต่อท้าย|นำหน้า',goal):
        return None
    candidates=[]
    for char,pattern in SYMBOLS.items():
        for match in re.finditer('(?:ลบ|ถอด|เอา|นำ|ตัด)(?:เครื่องหมาย|อักขระ|ตัว)?(?:'+pattern+')',goal,re.I):
            candidates.append((match.start(),dict(op='remove',value=char,quote=match[0])))
    for match in re.finditer(r'(?:ลบ|เอา|นำ|ตัด)(?:ข้อความ|ตัวอักษร|สัญลักษณ์|เครื่องหมาย)?\s*["“]([^"”]{1,10})["”]',goal):
        candidates.append((match.start(),dict(op='remove',value=match[1],quote=match[0])))
    numeric=r'(?:\d{1,3}|'+('|'.join(THAI))+')'
    for match in re.finditer(r'('+numeric+r')\s*(?:ตัว(?:อักษร)?|อักขระ|หลัก|ตำแหน่ง)\s*(แรก|ท้าย|สุดท้าย)',goal):
        num=int(match[1]) if match[1].isdecimal() else THAI[match[1]]
        prefix=goal[max(0,match.start()-6):match.start()]
        if re.search('ลบ|ไม่เอา|ทิ้ง|ตัดออก|ตัด',prefix):return None
        candidates.append((match.start(),dict(op='first' if match[2]=='แรก' else 'last',value=num,quote=match[0])))
    for op,pattern in [('upper','พิมพ์ใหญ่'),('lower','พิมพ์เล็ก'),('reverse','กลับลำดับตัวอักษร|ย้อนกลับตัวอักษร')]:
        for match in re.finditer(pattern,goal):
            candidates.append((match.start(),dict(op=op,value=None,quote=match[0])))
    if not candidates:return None
    return dict(exact=True,steps=[row for _,row in sorted(candidates,key=lambda row:row[0])])

def adjudicate(goal,tests,actual,ask,sep):
    if not sep:return None
    plan=explicit(goal)
    fn=compile_map(goal,plan) if plan else None
    if not fn:
        plan=ask(SYSTEM,json.dumps(dict(requirement=goal),ensure_ascii=False),560)
        fn=compile_map(goal,plan)
    if not fn:
        plan=ask(SYSTEM,json.dumps(dict(requirement=goal,check='ขั้นตอนต้องมีคำรองรับจากเจ้าของเท่านั้น',previous=plan),ensure_ascii=False),540)
        fn=compile_map(goal,plan)
    if not fn:return None
    verified=[]
    changes=[]
    for t,got in zip(tests,actual):
        y=sep.join(fn(s) for s in t['input'].split(sep))
        if y not in (got,t['expected']):return None
        if y!=t['expected']:changes.append(dict(original=t,verified=y,basis=plan['steps']))
        verified.append(dict(input=t['input'],expected=y))
    if len({t['expected'] for t in verified})<2:return None
    # Add independent probes, including punctuation and short values even when
    # all proposed examples have the same shape.
    token=next((op['value'] for op in plan['steps'] if op['op']=='remove'),'')
    for value in ['x', 'A'+token+'9'+token+'bcD0', 'aB12345'+sep+' a'+token+'8'+sep+'Z9']:
        if len(verified)>=8:break
        if all(t['input']!=value for t in verified):
            verified.append(dict(input=value,expected=sep.join(fn(s) for s in value.split(sep))))
    return verified,changes
