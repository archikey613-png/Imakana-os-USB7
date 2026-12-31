#!/usr/bin/env python3
import http.server as H, gzip, re, json, os, shutil, sqlite3, subprocess, time, urllib.parse as U
BASE=os.path.dirname(os.path.abspath(__file__)); DATA=os.path.expanduser('~/imakana-data')
MUSIC=[os.path.join(DATA,'music'),os.path.join(BASE,'music')]; os.makedirs(MUSIC[0],exist_ok=True)
T={'notes':'title content','tasks':'title due_date priority done','events':'event_date title','weather':'log_date temp condition memo','vault':'service username password','mail_drafts':'recipient subject body','settings':'key value'}
def q(s,a=()):
    c=sqlite3.connect(os.path.join(DATA,'imakana.db')); c.row_factory=sqlite3.Row
    with c: r=[dict(x) for x in c.execute(s,a)]
    c.close(); return r
for t,f in T.items(): q(f'create table if not exists {t}(id integer primary key,{",".join(f.split())})')
def put(t,o):
    k=[c for c in ['id']+T[t].split() if c in o]
    q(f'insert into {t}({",".join(k)}) values({",".join("?"*len(k))})',[o[c] for c in k])
def cpu():
    def r():
        v=list(map(int,open('/proc/stat').readline().split()[1:9])); return sum(v),v[3]+v[4]
    a=r(); time.sleep(.1); b=r(); return round(100*(1-(b[1]-a[1])/max(1,b[0]-a[0])),1)
def system():
    m={l.split(':')[0]:int(l.split()[1]) for l in open('/proc/meminfo')}; d=shutil.disk_usage(DATA)
    return dict(os='IMAKANA OS 0.1',is_linux_os=True,offline=True,cpu_percent=cpu(),mem_used_mb=(m['MemTotal']-m['MemAvailable'])//1024,mem_total_mb=m['MemTotal']//1024,disk_used_gb=round(d.used/1e9,2),disk_total_gb=round(d.total/1e9,2),time=time.strftime('%F %T'))
E=os.environ.get('EDICT_DIR','/usr/share/edict')
def lines(n):
    for f,op in ((os.path.join(E,n),open),(os.path.join(E,n+'.gz'),gzip.open)):
        if os.path.isfile(f):
            with op(f,'rb') as h: b=h.read()
            try: return b.decode('utf-8').splitlines()
            except UnicodeDecodeError: return b.decode('euc_jp','ignore').splitlines()
    return []
def edict(s):
    if not s: return []
    s=s.lower(); en=s.isascii(); w=re.compile(r'\b'+re.escape(s)+r'\b'); hit=[]
    for l in lines('edict'):
        if s not in l.lower(): continue
        head,_,g=l.partition('/'); k=(head.split() or [''])[0]
        kana=head[head.find('[')+1:head.find(']')] if '[' in head else k
        if en:
            gl=[re.sub(r'\([^)]*\)','',x).strip().lower() for x in g.split('/')]
            if s in gl or 'to '+s in gl: n=0
            elif any(w.search(x) for x in gl): n=1
            else: continue
        else:
            if s not in head: continue
            n=0 if s in (k,kana) else 1 if k.startswith(s) or kana.startswith(s) else 2
        hit.append((n,'(P)' not in g,len(k),k,kana,re.sub(r'\(P\)/?','',g).strip(' /').replace('/','; ')))
    return [x[3:] for x in sorted(hit)[:40]]
def hira(s): return ''.join(chr(ord(c)-96) if 'ァ'<=c<='ヶ' else c for c in s)
def kanji(s):
    out=[]
    if not s: return out
    for l in lines('kanjidic'):
        t=l.split()
        if not t or len(t[0])!=1 or t[0]=='#': continue
        mean=re.findall(r'\{([^}]*)\}',l); rd=[x for x in l.split('{')[0].split() if re.match(r'-?[ぁ-ヶ]',x)]
        if t[0] in s or hira(s) in [hira(x.replace('.','').strip('-')) for x in rd] or s.lower() in mean:
            num=lambda c:next((x[1:] for x in t if x[0]==c and x[1:].isdigit()),'?')
            out.append((t[0],'・'.join(rd),num('B'),num('S'),'; '.join(mean)))
    return out[:40]
class S(H.BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def out(self,o,code=200):
        b=json.dumps(o,ensure_ascii=False).encode(); self.send_response(code)
        self.send_header('Content-Type','application/json'); self.send_header('Content-Length',str(len(b))); self.end_headers(); self.wfile.write(b)
    def local(self): return self.headers.get('Host') in ('127.0.0.1:8765','localhost:8765')
    def do_GET(self):
        if not self.local(): return self.out({},403)
        p=U.unquote(U.urlparse(self.path).path)
        if p in ('/','/index.html'): return self.file(os.path.join(BASE,'index.html'),'text/html; charset=utf-8')
        if p.startswith('/music/'):
            n=os.path.basename(p)
            for d in MUSIC:
                f=os.path.join(d,n)
                if os.path.isfile(f): return self.file(f,'audio/mpeg')
        if p=='/api/music': return self.out({'tracks':sorted({n for d in MUSIC if os.path.isdir(d) for n in os.listdir(d) if n.lower().endswith(('.mp3','.ogg','.wav','.m4a'))})})
        if p=='/api/system': return self.out(system())
        if p=='/api/files': return self.out({'files':[dict(folder=os.path.relpath(r,DATA),name=n,type=os.path.splitext(n)[1][1:],size_kb=os.path.getsize(os.path.join(r,n))//1024) for r,_,fs in os.walk(DATA) for n in fs]})
        if p=='/api/backup': return self.out({t:q(f'select * from {t}') for t in T})
        if p.startswith('/api/table/') and p[11:] in T: return self.out({'rows':q(f'select * from {p[11:]}')})
        if p in ('/api/dict','/api/kanji'):
            s=U.parse_qs(U.urlparse(self.path).query).get('q',[''])[0].strip()[:40]
            return self.out({'hits':(edict if p=='/api/dict' else kanji)(s)})
        self.out({},404)
    def file(self,f,ct):
        size=os.path.getsize(f); a,b,code=0,size-1,200
        r=self.headers.get('Range','')
        if r.startswith('bytes='):
            x,_,y=r[6:].partition('-')
            try: a=int(x) if x else max(0,size-int(y)); b=min(int(y),size-1) if x and y else size-1; code=206
            except ValueError: pass
        self.send_response(code); self.send_header('Content-Type',ct); self.send_header('Accept-Ranges','bytes')
        if code==206: self.send_header('Content-Range',f'bytes {a}-{b}/{size}')
        self.send_header('Content-Length',str(b-a+1)); self.end_headers()
        with open(f,'rb') as h:
            h.seek(a); self.wfile.write(h.read(b-a+1))
    def do_POST(self):
        if not self.local() or 'application/json' not in self.headers.get('Content-Type',''): return self.out({},403)
        o=json.loads(self.rfile.read(int(self.headers.get('Content-Length',0))) or b'{}'); p=self.path; t=p[5:]
        if p=='/api/tasks/toggle': q('update tasks set done=not coalesce(done,0) where id=?',(o['id'],))
        elif p=='/api/volume': subprocess.run(['wpctl','set-volume','@DEFAULT_AUDIO_SINK@',f"{max(0,min(100,int(o['percent'])))}%"])
        elif p in ('/api/power/shutdown','/api/power/reboot'): subprocess.Popen(['systemctl','poweroff' if p.endswith('shutdown') else 'reboot'])
        elif p=='/api/restore':
            for t in T:
                if isinstance(o.get(t),list):
                    q(f'delete from {t}')
                    for row in o[t]: put(t,row)
        elif t=='settings': q('delete from settings where key=?',(o['key'],)); put(t,o)
        elif t in T: o.pop('id',None); put(t,o)
        else: return self.out({},404)
        self.out({'ok':True})
    def do_DELETE(self):
        a=self.path.split('/')
        if not self.local() or len(a)!=5 or a[2]!='delete' or a[3] not in T: return self.out({},404)
        q(f'delete from {a[3]} where id=?',(a[4],)); self.out({'ok':True})
H.ThreadingHTTPServer(('127.0.0.1',8765),S).serve_forever()
