"""Optional on-device Thai narration with word-for-word subtitle cues."""
import json,re,wave,threading
import work

def thai(text,path):
    import comtypes,comtypes.client
    comtypes.CoInitialize()
    try:
        def create(name):return comtypes.client.CreateObject('SAPI.'+name,dynamic=True)
        token=create('SpObjectToken')
        token.SetId(r'HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\Speech_OneCore\Voices\Tokens\MSTTS_V110_thTH_Pattara')
        speaker=create('SpVoice')
        speaker.Voice=token
        target=create('SpFileStream')
        target.Open(str(path.resolve()),3,False)
        try:
            speaker.AudioOutputStream=target
            speaker.Speak(text,16)
        finally: target.Close()
        with wave.open(str(path),'rb') as f:
            return f.getnframes()/float(f.getframerate())
    finally: comtypes.CoUninitialize()

def clock(sec):
    n=round(sec*1000)
    return f'{n//3600000:02}:{n//60000%60:02}:{n//1000%60:02},{n%1000:03}'

def mix(film,lines,duration):
    manifest=[];srt=[]
    for i,line in enumerate(lines):
        total=min(5,duration-i*5)
        if total<=0:break
        part=film.parent/f'voice{i:03d}.wav'
        wav=film.parent/f'tts{i:03d}.wav'
        if not line or total<2:
            work.run(['ffmpeg','-v','error','-y','-f','lavfi','-i','anullsrc=r=24000:cl=mono','-t',str(total),str(part)])
        else:
            length=thai(line,wav)
            speed=max(1,length/(total-.22))
            if speed>1.42:raise work.Blocked('บทบรรยายฉากที่ '+str(i+1)+' ยาวเกินภาพ')
            work.run(['ffmpeg','-v','error','-y','-i',str(wav),'-af',f'atempo={speed},apad','-ac','1','-ar','24000','-t',str(total),str(part)])
            srt.append(f'{len(srt)+1}\n{clock(i*5)} --> {clock(i*5+total-.12)}\n{line}\n')
        manifest.append("file '"+part.name+"'")
    if not srt: return False
    listing=work.atomic(film.parent/'voice.list','\n'.join(manifest))
    subs=work.atomic(film.with_suffix('.srt'),'\n'.join(srt))
    final=film.parent/'narrated.mp4'
    work.run(['ffmpeg','-v','error','-y','-i',str(film),'-f','concat','-safe','1','-i',str(listing),'-i',str(subs),
              '-map','0:v','-map','1:a','-map','2:s','-c:v','copy','-c:a','aac','-c:s','mov_text',
              '-metadata:s:s:0','language=tha','-movflags','+faststart',str(final)])
    result=work.probe(final,duration)
    if {'audio','subtitle','video'}-{s['codec_type'] for s in result['streams']}:
        raise work.Blocked('ส่งออกเสียงหรือคำบรรยายไม่ครบ')
    final.replace(film)
    return True
