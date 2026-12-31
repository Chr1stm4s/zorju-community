"""Dispatch independent work without running two roles on the same employee.
Only the orchestrators touch job state. A job revision owns its output folder.
"""
from __future__ import annotations
from contextlib import contextmanager
from dataclasses import dataclass
import queue
import threading
import time
import traceback
import work


def preference(value):
    if isinstance(value,int) and not isinstance(value,bool) and value>0:return value
    if isinstance(value,str) and value.isascii() and value.isdigit() and len(value)<10 and int(value)>0:return int(value)
    return 'auto'


def estimate(spec):
    """Concurrent actions share one inference service, not one model per actor.
    Reserve OS/UI memory and leave more CPU time free for CPU-only inference.
    """
    threads=max(1,spec.get('threads') or 1)
    ram=max(0,spec.get('ram') or 0)
    video=max(0,spec.get('vram') or 0)
    cpu=threads//2 if video>=4 else threads//4
    memory=int((ram-4)//(2 if video>=4 else 3)) if ram else 1
    return max(1,min(cpu,memory))


def capacity(o):
    choice=preference(o.profile().get('parallel'))
    limit=o.roster.recommended if choice=='auto' else choice
    return max(1,min(limit,len(o.people())))


@dataclass
class Ticket:
    job: int
    rev: int
    step: int
    actor: str
    phase: str
    title: str
    start: int = 0
    row: int = 0
    priority: float = 0


class Roster:
    """A lease covers one action, never a wait for another employee."""
    def __init__(self,o):
        self.o=o
        import model_store
        self.spec=model_store.machine()
        self.recommended=estimate(self.spec)
        self.busy={}
        self.running={}
        self.generations={}
        self.pending=[]
        self.changed=threading.Condition(o.lock)
        o.sql("""CREATE TABLE IF NOT EXISTS activity(
            id INTEGER PRIMARY KEY,job INTEGER,rev INTEGER,step INTEGER,
            actor TEXT,phase TEXT,title TEXT,start INTEGER,finish INTEGER,outcome TEXT)""")
        o.sql("CREATE INDEX IF NOT EXISTS activity_job ON activity(job,rev,id)")
        o.sql("UPDATE activity SET finish=?,outcome='interrupted' WHERE finish IS NULL",time.time_ns())

    def invalidate(self,jid):
        with self.changed:
            self.generations[jid]=self.generations.get(jid,0)+1
            self.changed.notify_all()

    def generation(self,jid):
        return self.generations.get(jid,0)

    def view(self):
        with self.o.lock:
            return [dict(job=t.job,rev=t.rev,step=t.step,actor=t.actor,phase=t.phase,
                         title=t.title,start=t.start//1000000)
                    for t in self.busy.values() if self.o.sql(
                        "SELECT 1 FROM jobs WHERE id=? AND rev=? AND state='run'",t.job,t.rev)]

    def ticket(self,j,step,actor,phase,title):
        return Ticket(j['id'],j['rev'],int(step),actor,phase,title[:140])

    @contextmanager
    def perform(self,j,step,actor,phase,title,check):
        t=self.ticket(j,step,actor,phase,title)
        t.priority=j['priority']+j['created']/120
        with self.changed:
            self.pending.append(t)
            try:
                while True:
                    check()
                    # Preserve priority between jobs, FIFO between equally ready tasks.
                    free=sorted((p for p in self.pending if p.actor not in self.busy),key=lambda p:p.priority)
                    if (len(self.busy)<capacity(self.o) and free and free[0] is t):break
                    self.changed.wait(.12)
                t.start=time.time_ns()
                t.row=self.o.db.execute("""INSERT INTO activity(job,rev,step,actor,phase,title,start,outcome)
                    VALUES (?,?,?,?,?,?,?,'running')""",(t.job,t.rev,t.step,t.actor,t.phase,t.title,t.start)).lastrowid
                self.busy[actor]=t
            finally:self.pending.remove(t)
        result='finished'
        try:
            self.o.state()
            check()
            yield
            check()
        except work.Interrupted:
            result='interrupted'
            raise
        except Exception:
            result='blocked'
            raise
        finally:
            with self.changed:
                self.busy.pop(actor,None)
                self.o.sql("UPDATE activity SET finish=?,outcome=? WHERE id=?",time.time_ns(),result,t.row)
                self.changed.notify_all()
            self.o.state()

    def explain(self,job=None):
        live=self.view()
        statements=[]
        for t in live:
            statements.append(f"งาน {t['job']} · {t['actor']} กำลัง{t['phase']} · {t['title']}")
        if not statements:statements.append('ตอนนี้ยังไม่มีใครกำลังลงมือ')
        lines=list(statements)
        if job:
            rows=self.o.sql("SELECT * FROM activity WHERE job=? AND rev=? ORDER BY id DESC LIMIT 32",job['id'],job['rev'])
            if rows:
                lines.append('\nช่วงเวลาที่แต่ละคนทำงานในงานที่ '+str(job['id']))
                def stamp(ts):return time.strftime('%H:%M:%S',time.localtime(ts/1e9))
                for row in reversed(rows):
                    finish=stamp(row['finish']) if row['finish'] else 'ขณะนี้'
                    lines.append(f"{stamp(row['start'])} – {finish}  {row['actor']} · {row['phase']} · {row['title']}")
        self.o.emit('preview',kind='text',title='ทีมที่กำลังทำงาน',body='\n'.join(lines))
        self.o.reply(' '.join(statements)[:220],remember=False)

    def _run(self,j):
        try:
            self.o.execute(j)
        except Exception:
            traceback.print_exc()
            self.o.sql("UPDATE jobs SET state='blocked',detail='ตรวจไฟล์และบอกให้ทำต่อ' WHERE id=? AND rev=? AND state='run'",j['id'],j['rev'])
        finally:
            with self.changed:
                self.running.pop(j['id'],None)
                self.o.helpers.pop(j['id'],None)
                self.o.wake.set()
                self.changed.notify_all()
            self.o.state()

    def dispatch(self):
        # Called under the office lock. Never dispatch a revision while the
        # previous one is unwinding, even after pause followed by quick resume.
        o=self.o
        slots=capacity(o)-len(self.running)
        if slots<=0:return
        todo=o.sql("""SELECT * FROM jobs WHERE state='queue'
                   ORDER BY priority - (? - created)/120,id""",time.time())
        leads={record[0] for record in self.running.values()}
        for j in sorted(todo,key=lambda x: x['staff'] in leads):
            if slots<=0:break
            if j['id'] in self.running:continue
            if o.quick.is_alive() and j['kind']=='note':continue
            j['_lease']=self.generation(j['id'])
            th=threading.Thread(target=self._run,args=(j,),daemon=True,name=f"office-{j['id']}-{j['rev']}")
            self.running[j['id']]=(j['staff'],th)
            o.sql("UPDATE jobs SET state='run',detail='กำลังจัดโต๊ะ' WHERE id=? AND rev=?",j['id'],j['rev'])
            th.start()
            slots-=1
            leads.add(j['staff'])
        if todo:o.state()

    def finish(self,timeout=.8):
        with self.changed:
            self.changed.notify_all()
            threads=[t for _,t in self.running.values()]
        limit=time.monotonic()+timeout
        for th in threads:th.join(max(0,limit-time.monotonic()))


def graph(team):
    """Fan out ready nodes and join dependencies, including after a restart."""
    steps={i:s for i,s in enumerate(team.d['steps'],1)}
    todo={i for i in steps if str(i) not in team.d['done']}
    ready={int(k) for k in team.d['done']}
    done=queue.Queue()
    running={}
    failed=[]
    interrupted=False
    def worker(n):
        exc=None
        try:team.step(n,steps[n])
        except Exception as err:exc=err
        finally:done.put((n,exc))
    while todo or running:
        if not interrupted:
            try:team.guard()
            except (work.Interrupted,work.Blocked) as err:
                interrupted=True
                failed.append((0,err))
        if not interrupted:
            pending=[i for i in sorted(todo) if set(steps[i]['needs'])<=ready]
            limit=capacity(team.o)
            busy={steps[i]['who'] for i in running}
            for i in pending:
                if len(running)>=limit:break
                if steps[i]['who'] in busy:continue
                th=threading.Thread(target=worker,args=(i,),daemon=True,name=f"part-{team.j['id']}-{i}")
                todo.remove(i)
                running[i]=th
                busy.add(steps[i]['who'])
                th.start()
        if not running:break
        n,err=done.get()
        running.pop(n).join()
        if err is None:ready.add(n)
        else:
            failed.append((n,err))
            if isinstance(err,work.Interrupted):interrupted=True
    if failed:
        stopped=next((e for i,e in failed if isinstance(e,work.Interrupted)),None)
        if stopped:raise stopped
        for n,err in failed:
            if not isinstance(err,work.Blocked):raise err
        # A question is more actionable than a dependent task's status.
        if team.d.get('question'):team.question(team.d['question'])
        raise sorted(failed,key=lambda x:x[0])[0][1]
    if todo:raise work.Blocked('ยังมีส่วนที่รอข้อมูลจากเพื่อน')

def gather(team,propose):
    """Collect independent offers, bounded by available people, without changing their order in the plan."""
    errors=queue.Queue()
    def worker(name):
        try:propose(name)
        except Exception as e:errors.put(e)
    offers=queue.SimpleQueue()
    for n in team.d['pool']:
        if n not in team.d['bids']:offers.put(n)
    def collect():
        while errors.empty():
            try:name=offers.get_nowait()
            except queue.Empty:return
            worker(name)
    threads=[threading.Thread(target=collect,name='offer-'+str(team.j['id'])+'-'+str(i),daemon=True)
             for i in range(min(capacity(team.o),offers.qsize()))]
    for th in threads:th.start()
    for th in threads:th.join()
    team.guard()
    if not errors.empty():raise errors.get()
