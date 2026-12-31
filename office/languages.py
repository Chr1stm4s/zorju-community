"""Runtime contracts for staff-authored programs. Only lab.child executes untrusted source."""
from __future__ import annotations
import re

NAMES={'javascript':'JavaScript','python':'Python','lua':'Lua','sql':'SQL'}
SUFFIX={'javascript':'js','python':'py','lua':'lua','sql':'sql'}
ALIASES={'js':'javascript','quickjs':'javascript','py':'python','python3':'python','sqlite':'sql',
         'sqlite3':'sql','ไพทอน':'python','ไพธอน':'python','ลูอา':'lua','จาวาสคริปต์':'javascript','เอสคิวแอล':'sql'}
HINTS={
'python':'Use Python 3: def run(input): with an indented body. Use Python indentation, NO closing braces. Prefer short, simple builtins, str.split, list comprehensions. Optional imports only math, json, re, csv, collections, itertools, statistics. No file APIs. Return str(...).',
'javascript':'Use standard synchronous JavaScript, function run(input) { ... }. Good for JSON, regex and string manipulation. Use String(...) and UTF-8, no modules.',
'sql':('Use a single read-only SQLite SELECT or WITH query for counts, sorting and grouping. No code wrapper. '
       'Input tables items(pos,value) = comma-separated values with surrounding spaces removed, lines(pos,value) = raw lines. '
       'These tables are ALREADY filled for you. Never split :input yourself. For lists, start directly with SELECT ... FROM items. Example: SELECT value FROM items GROUP BY value ORDER BY COUNT(*) DESC, value LIMIT 1. pos starts at 1. The entire input string is also bound to :input. No other tables. Return ONE row ONE cell. '
       'Use group_concat(value, \',\') and coalesce for empty values. SQLite upper/lower only support ASCII.'),
'lua':('Use Lua 5.4 for lightweight line scanners and simple string rules: function run(input) ... end. '
       'Built-in lines(input) yields each non-empty line, for example: function run(input) local t={} for line in lines(input) do table.insert(t,line) end return table.concat(t,",") end. Never use patterns for splitting lines. Use ipairs, pairs, type, tonumber, tostring, math, string, table, utf8. Local variables. Patterns are Lua patterns, not regex. '
       'String indices count bytes. No require, print, io, os or external libraries. Return tostring(...).')}
REASON={'python':'จัดลำดับและคำนวณข้อมูลเป็นรายการได้ตรงโจทย์','javascript':'สะดวกสำหรับแปลงข้อมูลและข้อความที่มีโครงสร้าง',
        'lua':'ใช้กฎสั้น ๆ ตรวจข้อความทีละช่วง','sql':'เหมาะกับการนับ เรียง และสรุปข้อมูลทีละกลุ่ม'}
def key(value):
    value=str(value or '').lower().strip()
    return ALIASES.get(value,value)

LANG_TOKEN=r'(python3?|ไพทอน|ไพธอน|java\s*script|จาวาสคริปต์|lua|ลูอา|sql(?:ite3?)?|เอสคิวแอล|js)(?![a-z])'
DIRECTIVE=r'(?:เขียน(?:โปรแกรม)?ด้วย|เขียน(?:เป็น)?|เลือก(?:ใช้|ระหว่าง)?|ใช้|ภาษา|ด้วย|เป็น)\s*(?:ภาษา)?\s*'
NEGATIVE=r'(?:อย่า|ห้าม|เว้น|ยกเว้น|ไม่(?:ต้อง|ให้|อยาก|เอา)?|งด|เลี่ยง|หลีกเลี่ยง)\s*'

def options(goal):
    """Keep a real choice when the owner names alternatives or rules out a runtime."""
    wanted=[]
    excluded=set()
    more=re.compile(r'\s*(?:หรือ|และ|กับ|,|/)\s*(?:ภาษา)?\s*'+LANG_TOKEN,re.I)
    for m in re.finditer('(?:'+NEGATIVE+'(?:'+DIRECTIVE+')?|'+DIRECTIVE+')'+LANG_TOKEN,goal,re.I):
        skip=bool(re.match(NEGATIVE,m[0]))
        names=[key(m[1].replace(' ',''))]
        end=m.end()
        while other:=more.match(goal,end):
            names.append(key(other[1].replace(' ','')))
            end=other.end()
        if skip:excluded.update(names)
        else:wanted.extend(names)
    return tuple(k for k in dict.fromkeys(wanted or ('python','javascript','sql','lua')) if k not in excluded)

def explicit(goal):
    available=options(goal)
    return available[0] if len(available)==1 else ''

def preference(goal):
    hard=explicit(goal)
    if hard:return hard
    if re.search('นับความถี่|ผลรวมแยก|แยกตาม|จัดกลุ่ม|มากที่สุด|มากสุด|น้อยสุด|จำนวนต่อกลุ่ม|ความถี่|เรียง.*(?:จำนวน|คะแนน)|group by|aggregate',goal,re.I):return 'sql'
    if re.search('JSON|เจสัน|ออบเจ็กต์|วัตถุข้อมูล|เว็บเพจ|คีย์ใน',goal,re.I):return 'javascript'
    if re.search('ทีละบรรทัด|ข้อความบันทึก|กรองบรรทัด|อักขระแรก|คำนำหน้า|log lines|prefix|ทีละอักขระ|ข้อความสั้น',goal,re.I):return 'lua'
    if re.search('คำนวณ|ทศนิยม|รายการ|ผลรวม|เฉลี่ย|ตัวเลข|ตัวท้าย|จุลภาค|ภาษาไทย|csv|ค่ากลาง|สถิติ|เรียงลำดับ|อุณหภูมิ',goal,re.I):return 'python'
    return 'javascript'

def from_source(source):
    if re.search(r'(?m)^\s*def\s+run\s*\(',source):return 'python'
    if re.match(r'^(?:SELECT|WITH)\b',source,re.I):return 'sql'
    m=re.search(r'\bfunction\s+run\s*\(\s*\w+\s*\)\s*(.)?',source,re.S)
    if m:return 'javascript' if m[1]=='{' else 'lua'
    return ''

def check_structure(source,lang):
    if lang not in NAMES or from_source(source)!=lang:raise ValueError('ใช้รูปแบบโปรแกรมตามภาษาที่เลือก คำสั่งต้องครบ')
    if lang=='python':python_tree(source)

def python_tree(source):
    import ast
    tree=ast.parse(source)
    modules={'math','json','re','csv','collections','itertools','statistics'}
    deny={'exec','eval','open','input_file','globals','locals','vars','breakpoint','__import__','print',
          'setattr','getattr','delattr','dir','help','exit','quit','compile','memoryview','type.__subclasses__'}
    found=0
    for stmt in tree.body:
        if not isinstance(stmt,(ast.Import,ast.ImportFrom,ast.FunctionDef)):
            raise ValueError('Python ใช้เฉพาะฟังก์ชันและโมดูลคำนวณที่รองรับ')
        if isinstance(stmt,ast.FunctionDef) and stmt.name=='run':
            found+=1
            if (len(stmt.args.args)+len(stmt.args.posonlyargs)!=1 or stmt.args.kwonlyargs or stmt.args.vararg
                or stmt.args.kwarg or stmt.args.defaults or stmt.decorator_list):
                raise ValueError('ต้องใช้ def run(input) รับข้อความเดียว')
    if found!=1:raise ValueError('ต้องมี def run เพียงหนึ่งฟังก์ชัน')
    for node in ast.walk(tree):
        if isinstance(node,ast.Import) and any(m.name not in modules for m in node.names):
            raise ValueError('เลือกโมดูลคำนวณที่รองรับเท่านั้น')
        if isinstance(node,ast.ImportFrom) and (node.level or node.module not in modules or any(n.name.startswith('_') or n.name=='*' for n in node.names)):
            raise ValueError('เลือกโมดูลคำนวณที่รองรับเท่านั้น')
        if ((isinstance(node,ast.Attribute) and node.attr.startswith('_')) or
            (isinstance(node,ast.Name) and (node.id.startswith('__') or node.id in deny)) or
            isinstance(node,(ast.ClassDef,ast.AsyncFunctionDef,ast.Await,ast.Global,ast.Nonlocal))):
            raise ValueError('งานนี้ใช้ได้เฉพาะการคำนวณในหน่วยความจำ')

def python_values(source,inputs):
    import sys
    from pathlib import Path
    from pydantic_monty import Monty
    python_tree(source)
    exe=(Path(sys._MEIPASS)/'isolated/monty.exe' if getattr(sys,'frozen',False) else
         Path(sys.executable).resolve().parent/'monty.exe')
    if not exe.is_file():raise ValueError('ไม่พบตัวประมวลผล Python ของออฟฟิศ')
    with Monty(binary_path=str(exe),max_processes=1,request_timeout=3) as pool:
        limits=dict(max_feed_duration_secs=.75,max_memory=40000000,max_recursion_depth=140,
                    max_suspensions=0,max_total_sleep_secs=0)
        result=[]
        for value in inputs:
            # No filesystem mount, OS callback, external module or Python lookup.
            with pool.checkout(limits=limits) as session:
                output=session.feed_run(source+'\nrun(zorju_value)',inputs={'zorju_value':value},print_callback=lambda *_:None)
                if not isinstance(output,str):raise ValueError('Python ต้องคืนผลเป็น str')
                result.append(output)
                if sum(len(s.encode('utf8')) for s in result)>1048576:raise ValueError('ผลลัพธ์ใหญ่เกินไป')
        return result

def lua_value(source,value):
    from lupa.lua54 import LuaRuntime
    vm=LuaRuntime(register_eval=False,register_builtins=False,max_memory=40000000)
    # Only the text loader has access to Lua's default globals. The program's
    # environment has no bridges to the host, loader, traceback, files or clock.
    execute=vm.eval("""function(source,input)
        local env={assert=assert, type=type, ipairs=ipairs, pairs=pairs, next=next,
          tonumber=tonumber, tostring=tostring, select=select, error=error,
          string=string, table=table, utf8=utf8, math=math}
        math.random=nil;math.randomseed=nil;string.dump=nil
        -- C locale case functions may change a single byte inside a UTF-8 character.
        local byte, char, gsub = string.byte, string.char, string.gsub
        string.upper=function(s) return (gsub(s,'[a-z]',function(c) return char(byte(c)-32) end)) end
        string.lower=function(s) return (gsub(s,'[A-Z]',function(c) return char(byte(c)+32) end)) end
        local match=string.gmatch
        env.lines=function(s) return match(s,'[^\\r\\n]+') end
        local init,reason=load(source..'\\nreturn run','tool','t',env)
        if not init then error(reason) end
        debug.sethook(function() error('step limit reached') end,'',5000000)
        local main=init()
        if type(main)~='function' then error('Expected function run(input)') end
        local result=main(input)
        debug.sethook()
        if type(result)~='string' then error('Expected a string') end
        return result
    end""")
    return execute(source,value)

def sql_value(source,value):
    import sqlite3,time
    if not re.match(r'^(?:select|with)\b',source,re.I):raise ValueError('SQL ต้องใช้ SELECT หรือ WITH')
    db=sqlite3.connect(':memory:',cached_statements=0)
    try:
        db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH,1048576)
        db.setlimit(sqlite3.SQLITE_LIMIT_SQL_LENGTH,96000)
        db.setlimit(sqlite3.SQLITE_LIMIT_EXPR_DEPTH,60)
        db.setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER,12)
        db.setlimit(sqlite3.SQLITE_LIMIT_ATTACHED,0)
        db.setlimit(sqlite3.SQLITE_LIMIT_COLUMN,64)
        db.executescript('PRAGMA temp_store=MEMORY; PRAGMA trusted_schema=OFF;'
                         'CREATE TABLE items(pos INTEGER PRIMARY KEY,value TEXT);'
                         'CREATE TABLE lines(pos INTEGER PRIMARY KEY,value TEXT);')
        if value.count(',')>100000 or value.count('\n')>100000:raise ValueError('แบ่งรายการเป็นชุดย่อย')
        db.executemany('INSERT INTO items VALUES(?,?)',enumerate((t.strip() for t in value.split(',')),1))
        db.executemany('INSERT INTO lines VALUES(?,?)',enumerate(value.splitlines(),1))
        db.commit()
        db.execute('PRAGMA query_only=ON')
        safe=set('abs avg cast char coalesce concat concat_ws count format group_concat hex ifnull iif instr json json_array json_array_length json_extract json_group_array json_group_object json_object json_quote json_type json_valid length like glob lower ltrim max min nullif printf quote replace round rtrim sign substr substring sum total trim typeof unicode upper row_number dense_rank rank lag lead'.split())
        def auth(action,a,b,schema,context):
            if action in (sqlite3.SQLITE_SELECT,sqlite3.SQLITE_RECURSIVE):return sqlite3.SQLITE_OK
            if action==sqlite3.SQLITE_READ and a in ('items','lines'):return sqlite3.SQLITE_OK
            if action==sqlite3.SQLITE_FUNCTION and (b or '').lower() in safe:return sqlite3.SQLITE_OK
            return sqlite3.SQLITE_DENY
        db.set_authorizer(auth)
        deadline=time.monotonic()+.72
        db.set_progress_handler(lambda:int(time.monotonic()>deadline),2000)
        rows=db.execute(source,{'input':value}).fetchmany(2)
        if len(rows)!=1 or len(rows[0])!=1 or rows[0][0] is None or isinstance(rows[0][0],bytes):
            raise ValueError('SQL ต้องคืนค่าช่องเดียว ใช้ group_concat หรือ coalesce')
        return str(rows[0][0])
    finally:db.close()
