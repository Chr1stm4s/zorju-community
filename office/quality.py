"""Check generated examples independently of the program. Never infer a target from a failing output."""
from __future__ import annotations
import json,re
import work,lab,witness

JUDGE="""You independently calculate the result for a disputed test for a local text transformation program.
You do not see the program or either proposed answer. Use exactly the owner's rule; any quoted target is a constant. Input and output are plain strings, numbers are returned as decimal text. Trim outer whitespace unless required, default list delimiter comma without spaces. If the specification is ambiguous answer certain false. Return JSON {"expected":"...", "certain":true}. No code, no explanation."""
def contract(goal):
    """Only encode an unambiguous rule, never the owner's sample, file path or website."""
    match=re.search(r'นับ(?:จำนวน)?ครั้ง(?:ที่)?(?:พบ|มี|เจอ)?\s*(?:คำว่า|ข้อความว่า|ข้อความ|คำ|ตัวอักษร)\s*["“]?([A-Za-z0-9_-]{1,42})["”]?(?=\s|ใน|จาก|ที่|$)',goal)
    if (match and 'ข้อความย่อย' in goal and not re.search(
            r'เฉพาะคำ|แยกตาม|ไม่รวม|ทั้งคำ|ไม่นับ|หาร|ร้อยละ|รวมคำ|ซ้อน|ยกเว้น|แทนที่|มากกว่า|น้อยกว่า|แยกบรรทัด|แยกเป็น|เครื่องหมาย|ตัวเลขไทย|ประโยค|และ(?:คำ|ข้อความ|ตัวอักษร)|json|csv',goal,re.I)):
        ignore=bool(re.search(r'ไม่สน(?:ใจ)?(?:ตัว)?พิมพ์|ไม่แยกพิมพ์|ไม่แยกตัวพิมพ์|case.insensitive',goal,re.I))
        return dict(op='count',literal=match[1],ignore=ignore)
    if (re.search(r'กลับลำดับ(?:ของ)?(?:รายการ|สมาชิก|ข้อมูล|คำ|ค่า)',goal)
          and re.search(r'คั่นด้วย(?:เครื่องหมาย)?(?:จุลภาค|คอมมา|ลูกน้ำ)',goal)
          and re.search(r'(?:ตัด|ลบ|ข้าม)ช่องว่าง(?:หัวท้าย|หน้า(?:และ)?หลัง)',goal)
          and re.search(r'(?:ข้าม|ตัด|ลบ|ไม่เอา)(?:รายการ|ค่า|ข้อความ|ช่อง)?ว่าง',goal)
          and not re.search(r'เรียง|ซ้ำ|ตัวพิมพ์|อักษร|ตัดตัว|เฉพาะ|ไม่(?:ต้อง)?กลับ|ยกเว้นรายการ|ตัวแรก|ตัวท้าย|กลับคำ|กลับข้อความ|เติม|เพิ่ม|เลขคี่|เลขคู่|แบ่งกลุ่ม|ถ้า|[;|]|json|csv|เว้นวรรคหลัง',goal,re.I)):
        return dict(op='reverse_items')
    if ('ตัวพิมพ์ใหญ่' in goal and re.search('ซ้ำ',goal) and re.search('ช่องว่าง|ค่าว่าง',goal)
          and re.search('จุลภาค|คอมมา|ลูกน้ำ',goal) and re.search('คงลำดับ|ลำดับเดิม|ตามลำดับแรก',goal)
          and not re.search(r'ยกเว้น|ยาวกว่า|สั้นกว่า|โดยแทน|เฉพาะรหัส|ขึ้นต้น|ลงท้าย|ตัดตัวเลข|ไม่(?:ลบ|ตัด|ต้องตัด|ต้องลบ)|เก็บ(?:รหัส)?ซ้ำ|คงค่าว่าง|ทั้งหมดทุก|ภายใน|ข้างใน|ทุกตำแหน่ง|นับจำนวน|กี่|แทนที่|แยกบรรทัด|ต่อบรรทัด|เว้นวรรคหลัง|เครื่องหมายอื่น|[;|]|json|csv',goal,re.I)):
        return dict(op='ordered_unique_upper')
    return None

def rules(spec):
    if not spec:return None
    if spec['op']=='count':
        literal=spec['literal']
        ignore=spec['ignore']
        def count(text):return str(text.lower().count(literal.lower()) if ignore else text.count(literal))
        challenge=['',literal,'ทดสอบ '+literal.swapcase(),literal+literal+' '+literal.upper(),'bad@test','xx'+literal+'yy']
        return count,challenge
    if spec['op']=='reverse_items':
        def reverse(text):
            values=[v.strip() for v in text.split(',') if v.strip()]
            return ','.join(values[i] for i in range(len(values)-1,-1,-1))
        return reverse,['c, a,b,b','','  สี, ,สอง ,  สาม','z,t,y,x,a']
    if spec['op']=='ordered_unique_upper':
        return (lambda text:','.join(dict.fromkeys(k.strip().upper() for k in text.split(',') if k.strip()))),[
                'a, A,b,b, c1','','foO,   ,bar , FOO','X1,X1, x1, สมุด, สมุด']
    raise lab.Invalid('ยังตรวจข้อกำหนดของโปรแกรมนี้ไม่ได้')

def reference(goal):
    return rules(contract(goal))

def validate(spec,value,actual):
    if not spec:return
    expected=rules(spec)[0](value)
    if expected!=actual:raise lab.Invalid('ผลจากข้อมูลจริงไม่ตรงกับข้อกำหนดที่ตรวจได้')

def guidance(spec):
    if not spec:return ''
    if spec['op']=='count':
        return ('Count non-overlapping occurrences of the literal '+json.dumps(spec['literal'])+
            (' ignoring case.' if spec['ignore'] else ' matching case exactly.')+
            ' Adjacent occurrences and substrings inside other words count. Avoid regular expressions and word boundaries. Split on the literal and count the gaps.')
    if spec['op']=='reverse_items':return 'Reverse the ORDER of nonempty items, keeping duplicates. Preserve the spelling of every item.'
    return 'Split on comma; trim ends, uppercase, remove empty values BEFORE deduplicating with stable insertion order. Join with comma, no spaces.'

def alternative(spec,code):
    """Compile a small known rule independently if repeated model repairs fail."""
    if not spec:return None
    if spec['op']=='count':
        literal=spec['literal']
        expr='input.toLowerCase()' if spec['ignore'] else 'input'
        needle=json.dumps(literal.lower() if spec['ignore'] else literal)
        new='function run(input) { return String('+expr+'.split('+needle+').length - 1); }'
        purpose='นับข้อความย่อย '+literal+' รวมตำแหน่งที่อยู่ชิดกัน'+(' โดยไม่แยกตัวพิมพ์' if spec['ignore'] else ' โดยแยกตัวพิมพ์')
    elif spec['op']=='ordered_unique_upper':
        new="""function run(input) {
  const values = new Set();
  for (const item of input.split(',')) {
    const text = item.trim().toUpperCase();
    if (text) values.add(text);
  }
  return Array.from(values).join(',');
}"""
        purpose='แปลงรายการคั่นด้วยจุลภาคเป็นตัวพิมพ์ใหญ่ ตัดช่องว่างหัวท้าย ค่าว่างและรายการซ้ำ คงลำดับเดิม'
    else:return None
    if code.get('language')=='python':
        if spec['op']=='count':
            new='def run(input):\n    return str('+('input.lower()' if spec['ignore'] else 'input')+'.count('+needle+'))'
        else:
            new="""def run(input):
    seen = []
    for item in input.split(","):
        text = item.strip().upper()
        if text and text not in seen:
            seen.append(text)
    return ",".join(seen)"""
    elif code.get('language')=='ruby':
        if spec['op']=='count':
            value='STDIN.read.downcase' if spec['ignore'] else 'STDIN.read'
            new='s = '+value+'\nSTDOUT.write(s.scan('+needle+').length.to_s)'
        else:new="values = STDIN.read.split(',').map { |v| v.strip.upcase }\nSTDOUT.write(values.reject(&:empty?).uniq.join(','))"
    elif code.get('language')=='typescript':
        new=("const input: string = require('node:fs').readFileSync(0, 'utf8');\n"+new.replace('run(input)','run(input: string)')+
             '\nprocess.stdout.write(run(input));')
    elif code.get('language','javascript')!='javascript':
        return None
    return dict(code,source=new,purpose=purpose,method='rule-recovery')

def audit(goal,tests):
    solver=reference(goal)
    if not solver:return tests,[]
    calc,more=solver
    checked=[]
    notes=[]
    for t in tests:
        result=calc(t['input'])
        if t['expected']!=result:notes.append(dict(original=t,verified=result))
        checked.append(dict(input=t['input'],expected=result))
    for value in more:
        if any(t['input']==value for t in checked):continue
        checked.append(dict(input=value,expected=calc(value)))
    # Keep adversarial cases even if the generated tests used every slot.
    combined=checked[:3]+checked[-5:] if len(checked)>8 else checked
    if len({v['expected'] for v in combined})<2:raise lab.Invalid('ต้องมีตัวอย่างที่ให้ผลต่างกัน')
    return combined,notes

def dispute(goal,tests,source,ask,language='javascript',evaluate=None):
    """No case is changed based solely on the program. Only a blind independent calculation can change it."""
    if reference(goal):return tests,[]
    values=[t['input'] for t in tests]
    try:actual=evaluate(values) if evaluate else lab.run(source,values,language)
    except lab.Invalid:return tests,[]
    # A program that never emits output cannot pass any diverse test suite.
    # Repair that first instead of spending one model call per nonempty example.
    if len(actual)==len(tests) and all(v=='' for v in actual) and len({t['expected'] for t in tests})>1:
        return tests,[]
    if any(t['expected']!=value for t,value in zip(tests,actual)):
        independent=witness.adjudicate(goal,tests,actual,ask,item_separator(goal))
        if independent:return independent
    result=[]
    changed=[]
    for t,value in zip(tests,actual):
        if t['expected']==value or not isinstance(value,str):
            result.append(t);continue
        answer=ask(JUDGE,json.dumps(dict(requirement=goal,input=t['input']),ensure_ascii=False),240)
        verified=answer.get('expected')
        if answer.get('certain') is not True or type(verified) not in (str,int,float) or str(verified) not in (value,t['expected']):
            raise work.Blocked('ขอรูปแบบคำตอบอีกตัวอย่าง คนตรวจกับคนเขียนยังตีความไม่ตรงกัน')
        if str(verified)!=t['expected']:
            changed.append(dict(original=t,verified=str(verified)))
            result.append(dict(input=t['input'],expected=str(verified)))
        else:result.append(t)
    if len(set(t['expected'] for t in result))<2:raise work.Blocked('ขอรูปแบบทดสอบที่มีคำตอบต่างกัน')
    return result,changed

def item_separator(goal):
    """Detect only an explicitly item-wise list mapping, with a stable order and separator."""
    if not re.search('แต่ละ|ทีละ(?:ตัว|ชิ้น|รายการ)|ทุกรายการ|แต่ละรายการ',goal):return None
    if re.search('คัดเฉพาะ|เรียง|สลับ|ซ้ำ|จัดอันดับ|นับจำนวน|รวมจำนวน|รวมยอด|กรอง|ข้าม|คัดออก|ตัดรายการ|เว้นบรรทัด|ขึ้นบรรทัด|บรรทัดใหม่|แยกบรรทัด|เป็นตาราง|json|csv|แยกเป็นกลุ่ม|แทน(?:ที่)?จุลภาค',goal,re.I):return None
    if re.search('จุลภาค|คอมมา|ลูกน้ำ|comma',goal,re.I) and 'ไม่เว้นวรรค' in goal and re.search('แยก|คั่น',goal):
        return ','
    return None

def item_tests(goal,cases):
    """Metamorphic test: applying an ordered map to A,B must preserve the two answers."""
    delim=item_separator(goal)
    if not delim:return cases
    singles=[row for row in cases if row['input'] and row['expected'] and delim not in row['input']+row['expected']]
    extended=cases[:]
    for pair in [singles[:3],singles[::-1][:2]]:
        if len(pair)<2 or len(extended)>=8:break
        x=delim.join(row['input'] for row in pair)
        y=delim.join(row['expected'] for row in pair)
        if not any(row['input']==x for row in extended):extended.append(dict(input=x,expected=y))
    return extended

def line_iterator(goal,code):
    """An iterator matching only CR or LF returns separators instead of records."""
    if code.get('language')!='lua' or 'บรรทัด' not in goal or code.get('method')=='line-recovery':return
    source=code['source']
    def substitute(m):
        pat=m['pat'].replace('\\n','\n').replace('\\r','\r')
        if pat.rstrip('*+') not in ('[\r\n]','[\n\r]','[\n]','\n','\r\n'):return m[0]
        return 'for '+m['line']+' in lines('+m['value']+') do'
    alt=re.sub(r"""for\s+(?P<line>\w+)\s+in\s+(?P<value>\w+):gmatch\(\s*(?P<quote>['"])(?P<pat>[^'"]{1,18})(?P=quote)\s*\)\s+do""",
               substitute,source)
    if alt!=source:return dict(code,source=alt,method='line-recovery')

def mapping(goal,code,cases):
    """A worker can keep its own proven single-item function and apply it to each item."""
    if code.get('language','javascript')!='javascript':return None
    sep=item_separator(goal)
    if not sep or code.get('method')=='map-recovery':return
    singles=[c for c in cases if sep not in c['input']]
    if sum(bool(c['input']) for c in singles)<2:return
    try:out=lab.run(code['source'],[c['input'] for c in singles])
    except lab.Invalid:return
    if out!=[c['expected'] for c in singles]:return
    delimiter=json.dumps(sep)
    src=('function run(input) {\n  const transform = (function () {\n'+code['source']+
         '\n    return run;\n  })();\n  return input.split('+delimiter+
         ').map(item => transform(item.trim())).join('+delimiter+');\n}')
    return dict(code,source=src,method='map-recovery')

def item_hint(goal):
    sep=item_separator(goal)
    if not sep:return ''
    return ('Critical input format: one string containing one OR MANY independent items, separated by '+
            json.dumps(sep)+'. Trim each item, transform it individually, keep every result in the same order and join using the same separator without spaces. Verify a multi-item case as well as short and long single items.')
