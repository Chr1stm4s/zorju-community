"""Make source-linked Excel tables from visible HTML or owner-selected CSVs. Never write formulas."""
from __future__ import annotations
import csv,io,json,re,zipfile
from xml.etree import ElementTree as ET
import work,forge

def requested(brief):
    return bool(re.search(r'(?:ไฟล์|ตาราง|เป็น|ส่งออก|ลง|เก็บ|ดึง|สร้าง|ทำ|ขอ|แปลง|รวบรวม).{0,240}?(?:excel|เอ็กเซล|เอ็กซ์เซล|เอกเซล|เอ็กเซลล์|เอ็กซ์เซลล์|xlsx)',brief,re.I))

def extract(page):
    """Expand row and column spans. Ignore hidden and nested tables and form values."""
    data=page.locator('table').evaluate_all(r"""tables => {
      const visible=el=>el.getClientRects().length && !['hidden','collapse'].includes(getComputedStyle(el).visibility);
      const result=[];let cells=0,chars=0;
      const tooBig=()=>({error:true});
      for (const table of tables) {
        if(!visible(table)||table.parentElement.closest('table')||table.getAttribute('role')==='presentation')continue;
        if(table.rows.length>3000||result.length>=20)return tooBig();
        const rows=[],spans=[];
        for(const tr of table.rows){
          if(!visible(tr))continue;
          const row=[];
          for(let x=0;x<spans.length;x++){
            if(spans[x] && spans[x].n>0){row[x]=spans[x].v;spans[x].n--;}
          }
          let col=0;
          for(const td of tr.cells){
            if(!visible(td))continue;
            while(row[col]!==undefined)col++;
            const width=td.colSpan||1, height=td.rowSpan===0?table.rows.length:td.rowSpan;
            if(col+width>80||height>3000)return tooBig();
            const v=td.querySelector('input,textarea,select,table')?'':td.innerText.replace(/\s+/g,' ').trim();
            if(v.length>12000)return tooBig();
            for(let k=0;k<width;k++,col++){
              if(row[col]!==undefined)return tooBig();
              row[col]=v;
              if(height>1)spans[col]={v,n:height-1};
            }
          }
          if(row.some(Boolean)){
            cells+=row.length;chars+=row.join('').length;
            if(cells>42000||chars>350000)return tooBig();
            rows.push(Array.from(row,v=>v||''));
          }
        }
        if(rows.length && rows.some(row=>row.length>1))
          result.push({label:(table.caption?.innerText||table.getAttribute('aria-label')||'').trim().slice(0,100),rows});
      }
      return {tables:result};
    }""")
    if data.get('error'):raise work.Blocked('ตารางซับซ้อนหรือใหญ่เกินไป ลองขอทีละหน้า')
    return data['tables']

def clean(raw):
    return re.sub(r'[\x00-\x08\x0B\x0C\x0E-\x1F\x7F]','',str(raw)).strip()

def local(brief,office):
    data=forge.from_file(office,brief)
    delimiter='\t' if re.search(r'\.tsv\b',brief,re.I) else ','
    try:rows=list(csv.reader(io.StringIO(data),delimiter=delimiter,strict=True))
    except (csv.Error,ValueError) as exc:raise work.Blocked('เปิดตารางไม่ได้ ตรวจเครื่องหมายแบ่งคอลัมน์และเครื่องหมายคำพูด') from exc
    label=re.search(r'[\wก-๙.-]+\.(?:csv|tsv)\b',brief,re.I)
    if not label:raise work.Blocked('ระบุไฟล์ต้นทาง .csv หรือ .tsv ในแฟ้มงานที่อนุญาต')
    return [dict(label=label[0],url=label[0],time='',rows=rows)]

def inputs(team,s):
    datasets=[]
    if not s['needs']:datasets=local(team.brief,team.o)
    else:
        for number in s['needs']:
            item=team.d['done'][str(number)]
            path=team.resolve(item)
            if not path:raise work.Blocked('ไฟล์อ้างอิงเปลี่ยนก่อนรวบรวมตาราง')
            if item['tool']=='browse':
                data=json.loads(path.with_name('proof.json').read_text(encoding='utf8'))
                tables=data.get('tables',[])
                if not tables:raise work.Blocked('ไม่พบตารางที่อ่านได้จาก '+data['url']+' ลองเลือกหน้าแสดงตารางหรือเปิดสคริปต์สำหรับเว็บนี้')
                for i,t in enumerate(tables,1):
                    datasets.append(dict(label=t.get('label') or data['title'][:70]+' · '+str(i),
                                         url=data['url'],time=data['time'],rows=t['rows']))
            elif item['tool']=='run_tool':
                plan=team.d['steps'][number-1]
                src=next((team.resolve(team.d['done'][str(k)]) for k in plan['needs'] if team.d['steps'][k-1]['tool']=='browse'),None)
                data=json.loads(src.with_name('proof.json').read_text(encoding='utf8')) if src else {}
                result=path.read_text(encoding='utf8')
                info=json.loads(path.with_name('receipt.json').read_text(encoding='utf8'))
                label=info['name']+' · รุ่น '+str(info['version'])
                try:
                    parsed=json.loads(result)
                    if isinstance(parsed,list) and parsed and all(isinstance(row,dict) for row in parsed):
                        columns=list(dict.fromkeys(k for row in parsed for k in row))
                        rows=[columns]+[[row.get(k,'') for k in columns] for row in parsed]
                    elif isinstance(parsed,list) and parsed and all(isinstance(row,list) for row in parsed):rows=parsed
                    else:rows=[['เครื่องมือ','ผลที่ตรวจแล้ว'],[label,result]]
                except ValueError:rows=[['เครื่องมือ','ผลที่ตรวจแล้ว'],[label,result]]
                datasets.append(dict(label=label,url=data.get('url','ข้อมูลจากทีม'),time=data.get('time',''),rows=rows))
    if not datasets or len(datasets)>32:raise work.Blocked('ขอข้อมูลระหว่าง 1 ถึง 32 ตารางต่อไฟล์')
    cells=0
    for part in datasets:
        rows=[[clean(v) for v in row] for row in part['rows'] if row and any(clean(v) for v in row)]
        if not rows or len(rows)>10000 or max(map(len,rows))>80 or any(len(v)>30000 for row in rows for v in row):
            raise work.Blocked('ตารางว่างหรือเกินขนาด ลองแบ่งตารางเป็นส่วนเล็กลง')
        width=max(map(len,rows))
        cells+=len(rows)*width
        if cells>120000:raise work.Blocked('มีมากกว่า 120,000 ช่อง ลองแบ่งไฟล์ก่อน')
        part['rows']=[row+['']*(width-len(row)) for row in rows]
    return datasets

def expected(part):
    return [[clean(part['label'])],[clean(part['url'])],['เก็บข้อมูลเมื่อ '+part['time'] if part['time'] else 'ข้อมูลจากแฟ้มในเครื่อง'],*part['rows']]

def write(lib,parts):
    stream=io.BytesIO()
    book=lib.Workbook(stream,dict(in_memory=True,strings_to_formulas=False,strings_to_urls=False,strings_to_numbers=False))
    book.set_properties({'title':'ตารางที่ตรวจแล้ว','author':'Zorju'})
    def style(**opts):return book.add_format({'font_name':'Leelawadee UI','font_size':11,'valign':'vcenter',**opts})
    title=style(bold=True,font_color='#FFFFFF',bg_color='#154F48',font_size=15,indent=1)
    link=style(font_color='#265C56',bg_color='#EAF5F0',indent=1)
    stamp=style(font_color='#6C7976',bg_color='#EAF5F0',font_size=10,indent=1)
    header=style(bold=True,font_color='#FFFFFF',bg_color='#995221',text_wrap=True,indent=1)
    normal=[style(bg_color=c,font_color='#213A38',text_wrap=True,indent=1) for c in ('#FFFFFF','#EFF6F3')]
    for i,part in enumerate(parts,1):
        sheet=book.add_worksheet('ตาราง '+str(i))
        sheet.hide_gridlines(2)
        sheet.set_tab_color('#24736C')
        sheet.freeze_panes(4,0)
        sheet.set_landscape();sheet.fit_to_pages(1,0);sheet.repeat_rows(0,3)
        rows=expected(part)
        width=len(rows[3])
        span=max(3,width)
        widths=[]
        for c in range(span):
            n=max([len(v[c]) for v in rows[3:120] if len(v)>c]+[12])
            w=max(18,min(54,n*1.16+5))
            widths.append(w)
            sheet.set_column(c,c,w)
        for idx,fmt in enumerate([title,link,stamp]):
            sheet.merge_range(idx,0,idx,span-1,'',fmt)
            sheet.write_string(idx,0,rows[idx][0],fmt)
            sheet.set_row(idx,36 if idx==0 else 23)
        for r,row in enumerate(rows[3:],3):
            length=1
            for c,v in enumerate(row):
                n=v.count('\n')+1+int(len(v)*1.1/widths[c])
                length=max(length,n)
                fmt=header if r==3 else normal[r%2]
                if v:sheet.write_string(r,c,v,fmt)
                else:sheet.write_blank(r,c,None,fmt)
            sheet.set_row(r,min(270,max(33 if r==3 else 26,17*length+9)))
        if len(rows)>4:sheet.autofilter(3,0,len(rows)-1,width-1)
    book.close()
    return stream.getvalue()

def open_book(path):
    """Read back our text-only spreadsheets without re-evaluating formulas or fetching links."""
    with zipfile.ZipFile(path) as z:
        if any(x.file_size>36_000_000 for x in z.infolist()) or sum(x.file_size for x in z.infolist())>75_000_000:
            raise work.Blocked('แฟ้ม Excel ใหญ่เกินขนาดที่ตรวจได้')
        if any(re.search('externalLinks|vbaProject',n,re.I) for n in z.namelist()):raise work.Blocked('เอกสารมีส่วนประกอบภายนอก')
        strings=[''.join(t.text or '' for t in x.findall('.//{*}t')) for x in ET.fromstring(z.read('xl/sharedStrings.xml'))]
        tabs=[]
        names=[s for s in z.namelist() if re.fullmatch('xl/worksheets/sheet[0-9]+.xml',s)]
        for i in range(1,len(names)+1):
            xml=ET.fromstring(z.read('xl/worksheets/sheet%d.xml'%i))
            if xml.find('.//{*}f') is not None or xml.find('.//{*}hyperlink') is not None:raise work.Blocked('ข้อมูลเว็บถูกแปลงเป็นสูตรหรือลิงก์')
            rows=[]
            for row in xml.findall('.//{*}sheetData/{*}row'):
                vals=[]
                for col in row.findall('{*}c'):
                    v=col.find('{*}v')
                    if v is None:vals.append('')
                    elif col.get('t')=='s':vals.append(strings[int(v.text)])
                    else:raise work.Blocked('ชนิดข้อมูล Excel เปลี่ยนไป')
                rows.append(vals[:1] if len(rows)<3 else vals)
            tabs.append(rows)
        return tabs

def verify(path,parts):
    try:tabs=open_book(path)
    except (ValueError,OSError,IndexError,KeyError,ET.ParseError,zipfile.BadZipFile) as exc:
        raise work.Blocked('ยังเปิดไฟล์ Excel ที่สร้างไม่ได้') from exc
    if tabs!=[expected(p) for p in parts]:raise work.Blocked('ตรวจทีละช่องแล้วพบข้อมูลต่างจากต้นฉบับ')
    return sum(len(p['rows']) for p in parts)

def preview(path):
    tabs=open_book(path)
    lines=[]
    for i,rows in enumerate(tabs,1):
        lines+=[[f'ตาราง {i}  ·  '+rows[0][0]],rows[1],*rows[3:55]]
    return lines[:250]
