"""Local solid modelling. The model can describe geometry but cannot execute code."""
import json,math,re,threading,uuid
import work,motion

SHAPES=('box','round','sphere','cylinder','cone','ring')
MAX_PARTS=36
LIMIT=24
VECTOR={'type':'array','items':{'type':'number'},'minItems':3,'maxItems':3}
FIELDS={'part':{'type':'string','maxLength':32},'shape':{'type':'string','enum':list(SHAPES)},'color':{'type':'string','pattern':'^#[0-9a-fA-F]{6}$'},
        'center':VECTOR,'size':VECTOR,'tilt':{'type':'integer'}}
SCHEMA={'type':'object','properties':{'parts':{'type':'array','minItems':2,'maxItems':MAX_PARTS,
        'items':{'type':'object','properties':FIELDS,'required':list(FIELDS),'additionalProperties':False}}},
        'required':['parts'],'additionalProperties':False}
SYSTEM="""Design a charming original 3D object for a tiny isometric office from the user's Thai description.
Return only JSON parts. Sculpt its recognizable silhouette with about 8 to 16 solids. Use coherent
proportions, symmetry, color accents, and small distinctive details. No text, no surrounding room.
Use coordinates in centimetres. X is right, Y is UP, Z is toward viewer. Ground at y=0.
Each center is [x,y,z] at the middle, size is FULL [width,height,depth], all dimensions positive.
Keep total height 50 to 150. Parts touch or overlap. No floating details. Cylinders and cones stand
upright, ring faces viewer in xy. tilt is rotation in degrees about z, normally 0.
Always write a short descriptive English part label before its geometry.
Construct open cabinets with 2 thin side panels, horizontal shelves and a thin back at negative z.
Never enclose other parts in a filled box. Put visible details ON a surface, not hidden inside.
Example: a gabled roof is a pair of elongated boards tilted at 35 and -35 degrees, meeting at the peak.
Finish the most iconic parts first and add smaller props last. No duplicates.
Use box for flat boards, round for rounded boxes, sphere for ellipsoids. Support furniture with legs
or a pedestal. A solid base of height 10 on the floor has center y=5. Use #RRGGBB colors."""

def validate(data,limit=MAX_PARTS):
    if not isinstance(data,dict) or set(data)!={'parts'}:raise ValueError()
    rows=data['parts']
    if not isinstance(rows,list) or not 2<=len(rows)<=limit:raise ValueError()
    for p in rows:
        if not isinstance(p,dict) or set(p)!=set(FIELDS) or p['shape'] not in SHAPES:raise ValueError()
        if not isinstance(p['part'],str) or len(p['part'])>32:raise ValueError()
        if not isinstance(p['color'],str) or not re.fullmatch('#[0-9a-fA-F]{6}',p['color']):raise ValueError()
        if type(p['tilt'])!=int or abs(p['tilt'])>360:raise ValueError()
        for key in ('center','size'):
            v=p[key]
            if not isinstance(v,list) or len(v)!=3:raise ValueError()
            for n in v:
                if type(n) not in (int,float) or not -500<=n<=500 or not math.isfinite(n):raise ValueError()
                if key=='size' and n<.01:raise ValueError()
    return rows

def design(model,brief,personality='',free=False):
    if not isinstance(brief,str) or not 1<=len(brief.strip())<=200:raise work.Blocked('บอกลักษณะของที่อยากได้ก่อน')
    if not model or model not in work.models():raise work.Blocked('เลือกโมเดลที่มีในเครื่องก่อน')
    work.check_queue(work.OLLAMA)
    body=dict(model=model,stream=False,think=False,keep_alive='2m',format=SCHEMA if free else LAYERS,
        options=dict(num_ctx=4096,num_predict=2600,temperature=.5),
        messages=[dict(role='system',content=SYSTEM if free else INSTRUCTION),dict(role='user',content=brief.strip()+'\n'+personality)])
    answer=work.api(work.OLLAMA+'/api/chat',body,timeout=360)
    if answer.get('done_reason')=='length':raise work.Blocked('แบบซับซ้อนเกินไป ลองขอชิ้นงานที่เรียบง่ายขึ้น')
    obj=json.loads(answer['message']['content'])
    rows=validate(obj) if free else validate({'parts':assemble(obj['levels'])},90)
    # Discard labels and duplicate solids. Draw only numeric geometry and validated colours.
    clean=[]
    seen=set()
    for row in rows:
        key=(row['shape'],tuple(row['center']),tuple(row['size']),row['tilt'])
        if key in seen:continue
        seen.add(key)
        clean.append({k:v for k,v in row.items() if k!='part'})
    if len(clean)<2:raise work.Blocked('แบบนี้มีชิ้นส่วนซ้ำกัน ลองสร้างอีกครั้ง')
    return clean


STYLES=('auto','creative','quiet','active','polished','หนังสือ','โคมไฟ','ต้นไม้','เรียบ')
def style(office,actor,mode,art=None):
    if not actor or mode not in STYLES:raise ValueError()
    office.sql('UPDATE people SET desk=? WHERE id=?',mode,actor['id'])
    if art is not None:
        refs=office.get('deskArt',{})
        if art:refs[str(actor['id'])]=art
        else:refs.pop(str(actor['id']),None)
        office.set('deskArt',refs)

class Maker:
    def __init__(self,office):
        self.office=office
        self.draft=None
        self.active=None

    def rehearse(self,token,model,item,actor,intent):
        def current():
            return self.active==token and not self.office.stop.is_set()
        def progress(text):
            if current():self.office.emit('motionProgress',text=text)
        if not actor:actor=next(iter(self.office.people()),None)
        return self.office.studio.review(model,item,actor,intent,current,progress)

    def resize(self,msg):
        draft=self.draft
        size=msg['size']
        token=self.active=uuid.uuid4().hex
        self.office.emit('motionProgress',text='กำลังลองใช้กับขนาดใหม่')
        def run():
            try:
                item=dict(motion=draft['motion'],parts=draft['parts'],size=size,name=msg['name'])
                clip=self.rehearse(token,draft['model'],item,draft['actor'],draft['brief'])
                error=None
            except Exception:error='ยังซ้อมกับขนาดนี้ไม่ผ่าน ลองเลือกขนาดเดิม'
            with self.office.lock:
                if self.active!=token or self.office.stop.is_set():return
                self.active=None
                if error or self.draft is not draft:
                    return self.office.emit('makerError',op='storeObject',text=error or 'แบบเปลี่ยนแล้ว')
                draft.update(motion=clip,parts=item['parts'])
                self.dispatch(msg)
        threading.Thread(target=run,daemon=True).start()

    def generate(self,msg):
        office=self.office
        actor=next((p for p in office.people() if p['id']==msg.get('actor')),None)
        brief=msg.get('brief','')
        if not isinstance(brief,str):raise ValueError()
        brief=brief.strip()
        context=''
        if actor:
            personality=actor['desk']
            if personality not in STYLES[1:5]:personality=office.get('dressModes',{}).get(str(actor['id']),'auto')
            context='Designed by a '+personality+' employee. Their interest is '+actor['skill'][:100]+'.'
            if not brief:brief='Invent one imaginative personal desk ornament reflecting my specialty. Use colorful solids.'
        if not brief or len(brief)>200:raise ValueError()
        model=msg.get('model') or (actor and actor.get('model')) or office.profile().get('model')
        if not model and office.available:model=office.available[0]
        if model not in office.available:raise work.Blocked('เลือกสมองในเครื่องก่อนสร้างของ')
        if self.active:raise work.Blocked('กำลังสร้างแบบอยู่ ลองอีกครั้งเมื่อเสร็จ')
        size=msg.get('size','medium')
        if size not in ('small','medium','large'):raise ValueError()
        token=uuid.uuid4().hex
        self.active=token
        self.draft=None
        office.emit('making',model=model,voice=bool(msg.get('voice')))
        def run():
            try:
                clip=None
                if msg.get('kinetic') is True:
                    import kinetics
                    office.emit('motionProgress',text='กำลังออกแบบกลไกและจังหวะของแต่ละชั้น…')
                    parts,clip=kinetics.create(model,brief,size,lambda:self.active==token and not office.stop.is_set())
                else:parts=design(model,brief,context,msg.get('free') is True)
                result={'id':'art'+token,'parts':parts}
                if self.active!=token or office.stop.is_set():return
                office.emit('motionProgress',text='กำลังคิดวิธีใช้และออกแบบท่าทาง…')
                try:
                    clip=clip or motion.compose(model,brief,parts,context,lambda:self.active==token and not office.stop.is_set())
                    item=dict(parts=parts,motion=clip,name=brief,size=size)
                    result['motion']=self.rehearse(token,model,item,actor,context or brief)
                    result['parts']=item['parts']
                except work.Blocked as e:
                    result['warning']=str(e)
                except Exception:
                    result['warning']='สร้างของแล้ว แต่ยังไม่มีท่า AI เก็บเข้าคลังแล้วลองออกแบบท่าอีกครั้งได้'
            except work.Blocked as e:result={'error':str(e)}
            except Exception:result={'error':'สร้างแบบไม่ได้ ลองระบุรูปทรงให้ง่ายขึ้น หรือเปลี่ยนโมเดล'}
            with office.lock:
                if self.active!=token or office.stop.is_set():return
                self.active=None
                if 'parts' in result:self.draft=dict(result,brief=brief,model=model,actor=actor)
                office.emit('made',**result)
                if msg.get('voice'):
                    office.emit('say',name=actor['name'] if actor else 'Zorju',
                        text=result.get('error','สร้างแบบแล้ว เปิดโรงประดิษฐ์เพื่อดูและบันทึกได้เลย'))
        threading.Thread(target=run,daemon=True).start()

    def animate(self,msg):
        office=self.office
        key,model=msg.get('id'),msg.get('model')
        before=office.get('objects',{}).get(key)
        if not before or model not in office.available:raise ValueError()
        if self.active:raise work.Blocked('กำลังสร้างแบบอยู่')
        direction=msg.get('direction','')
        if not isinstance(direction,str) or len(direction)>220:raise ValueError()
        token=self.active=uuid.uuid4().hex
        office.emit('motionProgress',text=('กำลังเตรียมซ้อมกับ ' if msg.get('retest') else 'กำลังคิดท่าใหม่ให้ ')+before['name'])
        def run():
            try:
                old=before.get('motion',{}).get('action','')
                if msg.get('retest') is True and old and before['motion'].get('version')==2:
                    clip=before['motion']
                else:
                    intent=old if msg.get('retest') is True else direction.strip() or ('Invent a different interaction from '+old if old else '')
                    clip=motion.compose(model,before['name'],before['parts'],intent,
                                        lambda:self.active==token and not office.stop.is_set())
                actor=next((p for p in office.people() if p['name']==before.get('designer')),None)
                item=dict(before,motion=clip,libraryId=key)
                clip=self.rehearse(token,model,item,actor,direction.strip() or clip['action'])
                error=None
            except work.Blocked as e:error=str(e)
            except Exception:error='ยังสร้างท่าใหม่ไม่ได้ ลองเปลี่ยนสมองแล้วสร้างอีกครั้ง'
            with office.lock:
                if self.active!=token or office.stop.is_set():return
                self.active=None
                catalog=office.get('objects',{})
                if catalog.get(key)!=before:error='ชิ้นงานเปลี่ยนไปแล้ว จึงยังไม่เปลี่ยนท่า'
                if error:return office.emit('makerError',op='animateObject',text=error)
                catalog[key].update(motion=clip,use='motion',parts=item['parts'])
                office.set('objects',catalog)
                office.state()
                office.emit('makerSaved',op='animateObject',id=key)
        threading.Thread(target=run,daemon=True).start()

    def dispatch(self,msg):
        office=self.office
        with office.lock:
            try:
                op=msg['op']
                if op=='animateObject':return self.animate(msg)
                if op=='makeObject':return self.generate(msg)
                if op=='cancelObject':
                    self.active=None
                    return office.emit('made',error='ยกเลิกการรับแบบแล้ว โมเดลอาจประมวลผลต่ออีกสักครู่')
                catalog=office.get('objects',{})
                key=msg.get('id')
                if op=='storeObject':
                    if not self.draft or key!=self.draft['id']:raise ValueError()
                    if len(catalog)>=LIMIT:raise work.Blocked('คลังเต็มแล้ว ลบชิ้นที่ไม่ใช้ก่อนบันทึก')
                    name=msg.get('name','')
                    if not isinstance(name,str) or not 1<=len(name.strip())<=36 or not name.isprintable():raise ValueError()
                    if msg.get('size') not in ('small','medium','large'):raise ValueError()
                    if self.active:raise work.Blocked('กำลังซ้อมท่าอยู่')
                    report=self.draft.get('motion',{}).get('review')
                    if report and report['size']!=msg['size']:return self.resize(msg)
                    from habitat import action
                    usage=action(dict(name=name+' '+self.draft.get('brief','')))
                    catalog[key]=dict(parts=self.draft['parts'],name=name.strip(),size=msg['size'],use=usage,clearance=True)
                    if self.draft.get('motion'):
                        catalog[key].update(use='motion',motion=self.draft['motion'])
                    office.set('objects',catalog)
                    self.draft=None
                elif op=='dropObject':
                    if key not in catalog:raise ValueError()
                    if key in office.get('floorPlan',{}) or key in office.get('deskArt',{}).values():
                        raise work.Blocked('เก็บชิ้นนี้ออกจากห้องและโต๊ะก่อนลบ')
                    del catalog[key]
                    office.set('objects',catalog)
                elif op=='setDesk':
                    actor=next((p for p in office.people() if p['id']==msg.get('actor')),None)
                    if key!='' and key not in catalog:raise ValueError()
                    style(office,actor,msg.get('mode'),key)
                else:return
                office.state()
                office.emit('makerSaved',op=op,id=key)
            except work.Blocked as e:office.emit('makerError',text=str(e),op=op)
            except (ValueError,TypeError):office.emit('makerError',op=op,text='ตรวจชื่อ ชิ้นงาน และพนักงานอีกครั้ง')

# A second modelling method uses successive layers. Only the model chooses the pieces,
# proportions and patterns. The assembler supplies contact heights and symmetry.
PATTERNS=('single','four_legs','two_sides','arch','gable','rainbow_row','radial','polka_dots','open_shelf')
LAYER={'label':{'type':'string','maxLength':32},'pattern':{'type':'string','enum':list(PATTERNS)},
       'shape':FIELDS['shape'],'color':FIELDS['color'],'size':VECTOR}
LAYERS={'type':'object','properties':{'levels':{'type':'array','minItems':2,'maxItems':9,
        'items':{'type':'object','properties':LAYER,'required':list(LAYER),'additionalProperties':False}}},
        'required':['levels'],'additionalProperties':False}
INSTRUCTION="""Design one imaginative, recognizable 3D object from a Thai request.
Describe 3 to 8 successive horizontal levels from bottom to top. Levels stack automatically, no gaps.
Size is the full envelope [width,height,depth] in cm, e.g. [60,5,40] for a thin shelf, [12,45,12] for a stem.
Use coherent proportions and varied colors. State the English role of the level in label.
Pattern single is one primitive. Use sphere for organic curves and domes, cylinder for round bases.
four_legs makes legs, two_sides makes supports, open_shelf makes a hollow wooden cubby,
rainbow_row creates thin colorful vertical elements side by side, gable makes two sloped pieces forming a peaked roof.
radial makes a circle of petals. polka_dots makes a solid ellipsoid with contrasting white dots on the surface.
arch makes two side supports and a crossbar. Always use the fitting pattern. No room or surrounding props.
Avoid redundant layers. Only output the requested object."""
def assemble(levels):
    if not isinstance(levels,list) or not 2<=len(levels)<=9:raise ValueError()
    parts=[]
    y=0
    for index,layer in enumerate(levels):
        if not isinstance(layer,dict) or set(layer)!=set(LAYER):raise ValueError()
        kind=layer['pattern']
        shape,color=layer['shape'],layer['color']
        if kind not in PATTERNS or shape not in SHAPES:raise ValueError()
        w,h,d=layer['size']
        if not all(type(n) in (float,int) and .25<=n<=200 for n in (w,h,d)):raise ValueError()
        def part(x,dy,z,a,b,c,style=shape,paint=color,tilt=0):
            parts.append(dict(part='',shape=style,color=paint,center=[x,y+dy,z],size=[a,b,c],tilt=tilt))
        if kind=='four_legs':
            size=min(w,d)*.14
            # Cap separated supports under a rounded or narrow next layer.
            following=levels[index+1] if index+1<len(levels) else {}
            if not isinstance(following,dict):raise ValueError()
            top=following.get('size') or [0,0,0]
            flush=(following.get('pattern')=='single' and following.get('shape')=='box'
                   and top[0]>=w*.9 and top[2]>=d*.9)
            cap=0 if flush else min(h*.17,min(w,d)*.08)
            for i in (-1,1):
                for j in (-1,1):part(i*w*.38,(h-cap)/2,j*d*.38,size,h-cap,size,shape if shape in ('round','cylinder') else 'box')
            if cap:part(0,h-cap/2,0,w,cap,d,'box')
        elif kind in ('arch','two_sides','open_shelf'):
            t=min(w*.08,h*.14)
            for i in (-1,1):part(i*(w-t)/2,h/2,0,t,h,d,'box')
            if kind!='two_sides':part(0,h-t/2,0,w-2*t,t,d,'box')
            if kind=='open_shelf':
                part(0,t/2,0,w-2*t,t,d,'box')
                part(0,h/2,-d*.46,w-2*t,h-2*t,d*.08,'box')
        elif kind=='gable':
            slope=math.degrees(math.atan2(h,w/2))
            for i in (-1,1):part(i*w*.25,h*.5,0,math.hypot(w*.5,h)*1.06,w*.07,d,'round',color,round(-i*slope))
        elif kind=='rainbow_row':
            lip=min(h*.08,w*.04)
            part(0,lip/2,0,w,lip,d,'box','#a77147')
            part(0,h-lip/2,0,w,lip,d,'box','#a77147')
            for i,paint in enumerate([color,'#f2aa48','#55739b','#62b794','#df6054','#ffcb74','#668297']):
                b=(h-2*lip)*(1-(i*3%5)*.056)
                part((i-3)*w/7,lip+b/2,0,w/7.45,b,d*.98,'box',paint)
        elif kind in ('radial','polka_dots'):
            part(0,h/2,0,w,h,d,'sphere')
            for i in range(9):
                a=2*math.pi*i/9
                if kind=='radial':part(w*.44*math.sin(a),h*.47,d*.44*math.cos(a),w*.39,h*.86,d*.39,'sphere')
                else:
                    size=min(w,d,h*2)*.15
                    part(w*.45*math.sin(a),h*.705,d*.45*math.cos(a),size,size,size,'sphere','#fff5df')
        else:part(0,h/2,0,w,h,d)
        y+=h
    return parts
