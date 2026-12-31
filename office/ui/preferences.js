const $=id=>document.getElementById(id);
const windows={allowJq:'jq',rg:'rg',pandoc:'pandoc'};
const element=(tag,cls,txt)=>{
 const e=document.createElement(tag);
 if(cls)e.className=cls;
 if(txt!=null)e.textContent=txt;
 return e
};
function addSite(item,state,send){
 const root=$('sites');
 if(root.children.length>=12)return;
 const block=element('section','site');
 const top=element('div','top'),remove=element('button',null,'×');
 remove.type='button';remove.setAttribute('aria-label','นำเว็บนี้ออก');
 top.append(element('b',null,'เว็บโปรด'),remove);block.append(top);
 remove.onclick=()=>{block.remove();$('addSite').disabled=false};
 function field(parent,name,txt,placeholder='',max=320,type='text'){
  const title=element('label',null,txt),input=element(type==='select'?'select':'input');
  input.name=name;
  if(type==='select'){
    input.append(new Option('อ่านและเตรียมฟอร์มเท่านั้น',''));
    for(const p of state.people)input.append(new Option('ให้ '+p.name+' ส่งฟอร์มได้',p.name))
  }else if(type==='checkbox'){
    input.type='checkbox';input.checked=!!item[name];title.prepend(input)
  }else{
    input.type=type;input.maxLength=max;input.placeholder=placeholder;
    input.required=true;input.autocomplete='off';input.spellcheck=false;
    if(type==='url')input.pattern='https://.+';
  }
  if(type!=='checkbox'){input.value=item[name]||'';title.append(input)}
  parent.append(title);return input
 }
 field(block,'name','ชื่อที่ใช้เรียก','ไพทอน',40);
 const url=field(block,'url','หน้าเว็บที่อนุญาต','https://www.python.org/',480,'url');
 const session=field(block,'session',' ใช้บัญชีแยกสำหรับเว็บนี้','',0,'checkbox');
 const signIn=element('button',null,'เปิดหน้าต่างเข้าสู่ระบบ');signIn.type='button';
 const note=element('p',null,'บันทึกก่อนแล้วเปิดตั้งค่าอีกครั้งเพื่อเข้าสู่ระบบเอง ใช้บัญชีเฉพาะงานนี้เท่านั้น ทุกคนในทีมอ่านหน้านี้ได้ ปิดสิทธิ์ที่นี่และออกจากระบบบนเว็บเมื่อต้องการเลิกใช้');
 block.append(signIn,note);
 const refreshLogin=()=>{
   signIn.hidden=!session.checked;
   note.hidden=!session.checked;
   signIn.disabled=!(state.prefs.sites||[]).some(x=>x.session&&x.url===url.value);
 };
 signIn.onclick=()=>send('siteLogin',{url:url.value});
 url.addEventListener('input',refreshLogin);session.onchange=refreshLogin;refreshLogin();
 const scripted=field(block,'scripted',' เปิดสคริปต์ในเว็บนี้เพื่ออ่านหน้าแบบโต้ตอบ','',0,'checkbox');
 const who=field(block,'who','สิทธิ์ของพนักงาน','',0,'select');
 const grant=element('div','grant');block.append(grant);
 field(grant,'endpoint','หน้ารับข้อมูลของฟอร์ม','เช่น /submit',480);
 field(grant,'button','ข้อความบนปุ่มที่อนุญาต','เช่น บันทึก',60);
 field(grant,'success','ข้อความที่เว็บแสดงหลังรับข้อมูลสำเร็จ','เช่น รับข้อมูลเรียบร้อยแล้ว',120);
 const refresh=()=>{
   grant.hidden=!who.value;
   for(const f of grant.querySelectorAll('input'))f.disabled=!who.value;
   scripted.disabled=!!who.value;
   if(who.value)scripted.checked=false
 };
 who.onchange=refresh;refresh();
 root.append(block);$('addSite').disabled=root.children.length>=12;
 return block
}
export function loadPrefs(state,send){
 const p=state.prefs;
 const {recommended, machine}=state.workload||{};
 const select=$('parallel'),choice=p.parallel||'auto';
 select.replaceChildren(new Option('อัตโนมัติตามสเปกเครื่อง'+(recommended?' · '+recommended+' คน':''),'auto'));
 const max=Math.max(state.people.length,recommended||1);
 for(let n=1;n<=max;n++)select.add(new Option(n+' คน',String(n)));
 if(Number(choice)>max)select.add(new Option(choice+' คน',String(choice)));
 select.value=String(choice);
 $('parallelInfo').textContent=machine?'CPU '+machine.threads+' เธรด · RAM '+machine.ram+' GB · VRAM '+machine.vram+' GB — ทีมใหญ่กว่านี้แบ่งกันทำเป็นรอบได้':'';
 $('webRead').checked=p.web_read!==false;
 $('autoTools').checked=p.auto_tools!==false;
 $('windowsAuto').checked=p.windows_auto!==false;
 $('desktopControl').checked=p.desktop_control!==false;
 $('desktopInput').checked=p.desktop_input!==false;
 $('windowVision').checked=p.window_vision!==false;
 $('autoTools').onchange=$('windowsAuto').onchange=$('desktopControl').onchange=$('windowVision').onchange=()=>{
   $('windowsAuto').disabled=!$('autoTools').checked;
   $('desktopControl').disabled=!$('autoTools').checked||!$('windowsAuto').checked;
   $('windowVision').disabled=$('desktopControl').disabled||!$('desktopControl').checked;
   $('desktopInput').disabled=$('windowVision').disabled||!$('windowVision').checked;
 };
 $('autoTools').onchange();
 $('portable').checked=!!p.portable;
 $('settingsError').hidden=true;
 for(const [id,key] of Object.entries(windows))$(id).checked=p.windows?.includes(key)||false;
 $('toolList').replaceChildren();
 for(const t of state.tools||[]){
   const card=element('div','tool');
   card.append(element('b',null,t.name+' · '+({javascript:'JavaScript',typescript:'TypeScript',php:'PHP',sql:'SQL'}[t.language]||((t.language||'').slice(0,1).toUpperCase()+(t.language||'').slice(1))||'JavaScript')+' · รุ่น '+t.version),element('small',null,t.purpose),
               element('small',null,t.author+' สร้าง · ใช้แล้ว '+t.uses+' ครั้ง'));
   $('toolList').append(card)
 }
 for(const t of state.windows_apps||[]){
   const card=element('div','tool');
   const area=t.private?'เฉพาะออฟฟิศ':t.scope==='machine'?'Windows ทุกบัญชี':'Windows บัญชีนี้';
   card.append(element('b',null,t.name+' '+t.version+' · '+area),
               element('small',null,t.publisher+' · '+t.license),
               element('small',null,t.source),
               element('small',null,t.enabled?'พูดว่า “หยุดใช้โปรแกรม '+t.name+'” เพื่อปิด':'หยุดใช้แล้ว · พูดว่า “เปิดใช้โปรแกรม '+t.name+'” เพื่อเปิด'));
   $('toolList').append(card)
 }
 for(const t of state.free_tools||[]){
   const card=element('div','tool');
   card.append(element('b',null,t.name+' '+t.version+' · '+t.license),
               element('small',null,t.employee+' ติดตั้ง · ใช้แล้ว '+t.uses+' ครั้ง'),
               element('small',null,t.enabled?'พูดว่า “หยุดใช้โปรแกรม '+t.name+'” เพื่อปิด':'หยุดใช้แล้ว · พูดว่า “เปิดใช้โปรแกรม '+t.name+'” เพื่อเปิด'));
   $('toolList').append(card)
 }
 $('sites').replaceChildren();$('addSite').disabled=false;
 for(const item of p.sites||[])addSite(item,state,send);
 $('addSite').onclick=()=>addSite({},state,send)?.querySelector('input')?.focus();
 $('useForm').hidden=!state.form;
 $('useForm').onclick=()=>{
  const old=[...$('sites').children].find(x=>x.querySelector('[name=url]').value===state.form.url);
  if(old){
   old.querySelector('[name=endpoint]').value=state.form.endpoint;
   old.querySelector('[name=button]').value=state.form.buttons[0]||'';
   old.querySelector('[name=who]').focus()
  }else addSite({url:state.form.url,endpoint:state.form.endpoint,button:state.form.buttons[0]||''},state,send)?.querySelector('input')?.focus()
 }
}
export function collectPrefs(){
 const sites=[...$('sites').children].map(card=>{
  const result={};
  for(const f of card.querySelectorAll('input,select'))if(!f.disabled)result[f.name]=f.type==='checkbox'?f.checked:f.value.trim();
  return result
 });
 return {desktop_input:$('desktopInput').checked,window_vision:$('windowVision').checked,desktop_control:$('desktopControl').checked,auto_tools:$('autoTools').checked,windows_auto:$('windowsAuto').checked,parallel:$('parallel').value==='auto'?'auto':Number($('parallel').value),portable:$('portable').checked,
         windows:Object.entries(windows).filter(([id])=>$(id).checked).map(([,key])=>key),
         web_read:$('webRead').checked,sites}
}
