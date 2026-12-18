if __package__:
    from .storage import DATA
else:
    from storage import DATA
from flask import flash
if __package__:
 from .logger_csv import LOGGERS, import_logger
else:
 from logger_csv import LOGGERS, import_logger
from flask import Flask,request,session,redirect,render_template_string,abort,Response
import sqlite3,os,secrets,csv,io
from functools import lru_cache
from pathlib import Path
DATABASE = DATA / 'weather.db'
from werkzeug.security import generate_password_hash,check_password_hash
app=Flask(__name__); app.secret_key=os.environ.get('SECRET_KEY') or secrets.token_hex(32)
@app.context_processor
def branding():
 return {'logo': (Path(app.static_folder)/'logo.png').is_file()}

from contextlib import contextmanager, closing
@contextmanager
def db():
 with closing(sqlite3.connect(DATABASE)) as c, c:
  c.row_factory=sqlite3.Row
  yield c
with db() as c:
 c.execute('create table if not exists users(name text primary key, password text, role text)');c.execute('create table if not exists audit(dt text default current_timestamp, actor text, action text)')
 if not c.execute('select 1 from users').fetchone():
  p=os.getenv('PPRP_ADMIN_PASSWORD') or secrets.token_urlsafe(12)
  c.execute('insert into users values(?,?,?)',('admin',generate_password_hash(p),'admin'))
  if not os.getenv('PPRP_ADMIN_PASSWORD'): print('Initial admin password:',p,flush=True)
ST=['Simpai','Bukit Bangkong']
LEGACY_STATION='Tg Medang & Bkt Bangkong'
with db() as c:
 c.execute('create table if not exists readings(id integer primary key, station text, dt text, rain real,temp real,rh real,logger text,source text)')
 c.execute('create index if not exists idx on readings(station,dt)')
 c.execute('update readings set station=? where station=?',(ST[1],LEGACY_STATION))

def selected_station():
 station=request.args.get('station')
 return ST[1] if station==LEGACY_STATION else station
@app.route('/login',methods=['GET','POST'])
def login():
 if request.method=='POST':
  with db() as c:u=c.execute('select * from users where name=?',(request.form['name'],)).fetchone()
  if u and check_password_hash(u['password'],request.form['password']):session.clear();session['user']=u['name'];session['csrf']=secrets.token_hex(24);return redirect('/')
 error = '<p role="alert">Incorrect username or password.</p>' if request.method=='POST' else ''
 return render_template_string(BASE,body=error+'<h2>Sign in</h2><form method="post"><input name="name" placeholder="Username" autocomplete="username" autofocus required><input type="password" name="password" placeholder="Password" autocomplete="current-password" required><button>Sign in</button></form>')
@app.route('/logout')
def logout():session.clear();return redirect('/login')
@app.before_request
def guard():
 if request.endpoint in ('login','static'):return
 if not session.get('user'):return redirect('/login')
 with db() as c:u=c.execute('select role from users where name=?',(session['user'],)).fetchone()
 if not u:session.clear();return redirect('/login')
 request.role=u[0]
 if request.role not in ('admin','editor','viewer'):abort(403)
 if request.endpoint in ('entry','save','edit','upload_csv','piezo_upload') and request.role not in ('admin','editor'):abort(403)
 if request.endpoint in ('admin_panel','users','delete') and request.role!='admin':abort(403)
 if request.method=='POST' and request.form.get('csrf')!=session.get('csrf'):abort(403)
from datetime import date, timedelta
from math import floor, ceil

PERIODS = {
 'MR1': ('2024-08-01','2025-01-31'),
 'MR2': ('2025-02-01','2026-01-31'),
 'MR3': ('2026-02-01','2027-01-31'),
}

def current_period():
 return request.args.get('mr') or 'MR3'

def bounds():
 mr=current_period()
 if mr and mr not in PERIODS: abort(400)
 start,end=PERIODS[mr]
 try:
  for key in ('start','end'):
   value=request.args.get(key)
   if value:
    value=date.fromisoformat(value).isoformat()
    if key=='start': start=max(start,value)
    else: end=min(end or value,value)
 except ValueError: abort(400)
 return start,end

def filters():
 q=' where 1=1'
 args=[]
 start,end=bounds()
 station=selected_station()
 if station:
  q+=' and station=?'
  args.append(station)
 if start:
  q+=' and dt>=?'
  args.append(start)
 if end and end!='9999-12-31':
  q+=' and dt<?'
  args.append((date.fromisoformat(end)+timedelta(days=1)).isoformat())
 return q,args

def trends(monthly):
 if not monthly: return {}
 start,end=bounds()
 def month_index(value):
  return int(value[:4])*12+int(value[5:7])-1
 first=month_index(start or monthly[0][1])
 last=month_index(end or monthly[-1][1])
 keys=[f'{i//12:04}-{i%12+1:02}' for i in range(first,last+1)]
 months=[date.fromisoformat(k+'-01').strftime('%b %y') for k in keys]
 series=[(s,color) for s,color in zip(ST,['#45f79b','#77caff'])
         if not selected_station() or selected_station()==s]
 data={(r[0],r[1]):tuple(r) for r in monthly}
 charts=[]
 for col,title,unit in [(3,'Total rainfall','mm'),(4,'Mean temperature','?C'),(5,'Mean relative humidity','%')]:
  lines=[(s,color,[data.get((s,k),(None,)*6)[col] for k in keys]) for s,color in series]
  values=[v for _,_,points in lines for v in points if v is not None]
  low=0 if col==3 else floor(min(values,default=1))-1
  high=max(low+4,ceil(max(values,default=0))+1)
  high=low+4*ceil((high-low)/4)
  charts.append((title,unit,low,high,lines))
 return dict(charts=charts,months=months,series=series)

BASE='''<!doctype html><html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>PPRP MRV Portal</title><link rel="stylesheet" href="/static/console.css"><header><span class="signal" aria-hidden="true"><svg viewBox="0 0 40 40"><path d="M2 22H10L15 10L21 31L27 15L31 22H38" stroke="currentColor" stroke-width="2.5" fill="none"/></svg></span>{% if logo %}<img src="/static/logo.png" onerror="this.style.display='none'">{% endif %}<div><b>PPRP / MRV PORTAL</b><br><small>Pahang Peatland Restoration Project · MRV</small></div><div style="margin-left:auto">{% if session.user %}{{session.user}} · {{request.role}} | <a href="/logout">Sign out</a>{% endif %}</div></header><main>
{% if request.role %}
<nav aria-label="Modules">
{% for path,label in [('/','Weather Station'),('/piezometer','Piezometer'),('/project-map','Project Map'),('/canal-blocks','Canal Blocks'),('/grm','GRM'),('/assets','MRV Assets')] %}
<a href="{{path}}" {% if request.path==path or (path=='/assets' and request.endpoint=='asset_item') or (path=='/' and request.endpoint in ('entry','edit')) %}aria-current="page"{% endif %}>{{label}}</a>
{% endfor %}
{% if request.role=='admin' %}
<a href="/admin" {% if request.endpoint=='admin_panel' %}aria-current="page"{% endif %}>Admin Panel</a>
{% endif %}
</nav>
{% if request.endpoint in ('home','entry','edit') %}
<div class="periods sub"><a href="/" {% if request.endpoint=='home' %}aria-current="page"{% endif %}>Dashboard</a>
{% if request.role!='viewer' %}<a href="/key-in" {% if request.endpoint!='home' %}aria-current="page"{% endif %}>Key In</a>{% endif %}</div>
{% endif %}
{% endif %}
{% if body %}{{body|safe}}{% else %}BODY{% endif %}</main></html>'''
FILTER_FORM='''<form class="filters" method="get">
<div><span>Monitoring period</span><div class="periods">
{% for code in periods %}<a href="{{url_for(request.endpoint,mr=code,station=active_station or None)}}" {% if current_mr==code %}aria-current="true"{% endif %}>{{code}}</a>{% endfor %}
</div></div>
<input type="hidden" name="mr" value="{{current_mr}}">
<label>Station<select name="station"><option value="">All stations</option>{% for s in stations %}<option {% if active_station==s %}selected{% endif %}>{{s}}</option>{% endfor %}</select></label>
<label>From<input type="date" name="start" value="{{request.args.get('start','')}}"></label>
<label>To<input type="date" name="end" value="{{request.args.get('end','')}}"></label>
<button>Apply filters</button>
<a href="/export?{{request.query_string.decode()}}">Export CSV</a>
<a href="{{request.path}}">Reset</a>
{% if dates[0]>dates[1] %}<p role="alert">Dates outside monitoring period. Clear From and To.</p>{% endif %}</form>'''
RAW='''<section><h2>Raw observations</h2><div class="scroll"><table><tr>{% for h in ['ID','Station','Timestamp','Rain','Temp','RH','Logger','Source' ] + (['Action'] if entering else []) %}<th>{{h}}</th>{% endfor %}</tr>{% for r in rows %}<tr>{% for v in r %}<td class="{{'missing' if v is none else ''}}">{{v if v is not none else 'Missing'}}</td>{% endfor %}{% if entering %}<td><a href="/edit/{{r.id}}">Edit</a></td>{% endif %}</tr>{% endfor %}</table></div><p>Page {{page}} · {% if page>1 %}<a href="?{{query}}&page={{page-1}}">Previous</a> · {% endif %}{% if page*100 < total %}<a href="?{{query}}&page={{page+1}}">Next</a>{% endif %}</p></section>'''
DASHBOARD='''<h1>Weather station monitoring</h1><p>Historical observations · GMT+08:00 · Missing readings are not zero.</p>''' + FILTER_FORM + '''<div class="tiles">{% for label,val in metrics %}<div class="tile"><small>{{label}}</small><b>{{val}}</b></div>{% endfor %}</div>{% include 'trends.html' %}<section><h2>Monthly coverage & observations</h2><p>Green bars compare observed rainfall across the selected months and stations. Hourly coverage counts distinct hours containing all three readings. Rain totals and means below are observed values, including partial months; they are not full-month estimates.</p><div class="scroll"><table><tr><th>Station</th><th>Month</th><th>Complete hours</th><th>Rain observed (mm)</th><th>Mean temp (°C)</th><th>Mean RH (%)</th></tr>{% for r in monthly %}<tr>{% for v in r %}<td>{% if loop.index==4 and v is not none %}<div style="background:#38cf85;border-radius:4px;width:{{100*v/peak}}%;height:7px"></div>{% endif %}{{v if v is not none else 'Missing'}}</td>{% endfor %}</tr>{% endfor %}</table></div></section>''' + RAW
ENTRY='''<h1>Key In</h1>
<section id="upload"><h2>Upload CSV or Excel</h2>
{% for msg in get_flashed_messages() %}<p role="status"><strong>{{ msg }}</strong></p>{% endfor %}
<p>HOBOware CSV or single-sheet XLSX ? One station per file ? GMT+08:00 ? Rain (mm), Temp (?C), RH (%). Existing timestamps are skipped.</p>
<form action="/upload-csv" method="post" enctype="multipart/form-data" style="padding:0">
<input type="hidden" name="csrf" value="{{session.csrf}}">
<input type="file" name="file" accept=".csv,.xlsx" required aria-label="Logger CSV or XLSX">
<select name="logger" aria-label="Logger"><option value="">Detect logger from plot title</option>
{% for name in loggers %}<option>{{name}}</option>{% endfor %}</select>
<select name="order" aria-label="Date format"><option value="">Detect date format</option>
<option value="dmy">DD/MM/YYYY</option><option value="mdy">MM/DD/YYYY</option></select>
<button>Upload file</button> <a href="/static/logger-template.csv" download>Download template</a>
</form></section><section><h2>Key in observation</h2><form action="/save" method="post"><input type="hidden" name="csrf" value="{{session.csrf}}"><select name="station">{% for s in stations %}<option>{{s}}</option>{% endfor %}</select><input type="datetime-local" step="1" name="dt" required>{% for k in ['rain','temp','rh'] %}<input type="number" step="any" name="{{k}}" placeholder="{{k}} (blank = missing)">{% endfor %}<input name="logger" placeholder="Logger"><button>Add reading</button></form></section>''' + FILTER_FORM + RAW
ADMIN='''<h1>Admin Panel</h1><section><h2>User management</h2><form method="post" action="/users"><input type="hidden" name="csrf" value="{{session.csrf}}"><input name="name" required placeholder="Username"><input name="password" type="password" required minlength="12" placeholder="Password"><select name="role"><option>viewer</option><option>editor</option><option>admin</option></select><button>Create / update user</button></form>{% for u in users %}<p>{{u.name}} — {{u.role}}</p>{% endfor %}</section>'''
@lru_cache(maxsize=32)
def summary(q,a,modified_ns):
 # Reuse aggregates across pages until the SQLite file changes.
 with db() as c:
  m=c.execute('select count(*),sum(rain),avg(temp),avg(rh),sum(rain is null or temp is null or rh is null) from readings'+q,a).fetchone()
  monthly=c.execute("select station,substr(dt,1,7),count(distinct case when rain is not null and temp is not null and rh is not null then substr(dt,1,13) end),round(sum(rain),2),round(avg(temp),2),round(avg(rh),2) from readings"+q+' group by 1,2 order by 2,1',a).fetchall()
 return m,monthly

@app.route('/')
def home():
 return observations(entering=False)

@app.route('/key-in')
def entry():
 return observations(entering=True)

@app.route('/admin')
def admin_panel():
 with db() as c:
  accounts=c.execute('select name,role from users order by name').fetchall()
 return render_template_string(BASE.replace('BODY',ADMIN),users=accounts)

def observations(entering):
 q,a=filters();page=max(1,request.args.get('page',1,type=int));
 with db() as c:
  if entering:
   m=c.execute('select count(*) from readings'+q,a).fetchone()
   monthly=[]
  else:
   m,monthly=summary(q,tuple(a),DATABASE.stat().st_mtime_ns)
  rows=c.execute('select * from readings'+q+' order by dt,id limit 100 offset ?',a+[(page-1)*100]).fetchall()

 return render_template_string(BASE.replace('BODY',ENTRY if entering else DASHBOARD),stations=ST,metrics=zip(['Readings','Observed rain (mm)','Mean temperature (°C)','Mean RH (%)','Incomplete rows'],[round(x,2) if x is not None else 'Missing' for x in m]),total=m[0],peak=max([r[3] or 0 for r in monthly]+[1]),rows=rows,monthly=monthly,page=page,query='&'.join(k+'='+__import__('urllib.parse',fromlist=['quote']).quote(v) for k,v in request.args.items() if k!='page'),entering=entering,loggers=LOGGERS,periods=PERIODS,current_mr=current_period(),active_station=selected_station(),dates=bounds(),**trends(monthly))
@app.route('/upload-csv',methods=['POST'])
def upload_csv():
 try:
  with db() as c:
   result=import_logger(c,request.files.get('file'),ST,request.form.get('logger',''),request.form.get('order',''),session['user'])
  summary.cache_clear()
  flash(result)
 except (ValueError,csv.Error) as exc:
  flash('Nothing imported. '+str(exc)[:200])
 return redirect('/key-in#upload')

@app.route('/save',methods=['POST'])
def save():
 if request.role=='viewer':abort(403)
 f=request.form;station=f['station'];dt=f['dt'].replace('T',' ');vals=[float(f[k]) if f[k] else None for k in ['rain','temp','rh']];
 if station not in ST:abort(400)
 with db() as c:
  if f.get('id'):c.execute('update readings set station=?,dt=?,rain=?,temp=?,rh=?,logger=? where id=?',(station,dt,*vals,f['logger'],f['id']))
  else:c.execute('insert into readings(station,dt,rain,temp,rh,logger,source) values(?,?,?,?,?,?,?)',(station,dt,*vals,f['logger'],'Manual entry'))
  c.execute('insert into audit(actor,action) values(?,?)',(session['user'],'Save '+f.get('id','new')+' '+dt))
 return redirect('/key-in')
@app.route('/edit/<int:i>')
def edit(i):
 if request.role=='viewer':abort(403)
 with db() as c:r=c.execute('select * from readings where id=?',(i,)).fetchone()
 if not r:abort(404)
 return render_template_string(BASE.replace('BODY','''<h2>Edit observation {{r.id}}</h2><form method="post" action="/save"><input type="hidden" name="csrf" value="{{session.csrf}}"><input type="hidden" name="id" value="{{r.id}}"><select name="station">{% for s in stations %}<option {% if s==r.station %}selected{% endif %}>{{s}}</option>{% endfor %}</select><input name="dt" type="datetime-local" step="1" value="{{r.dt.replace(' ','T')}}" required>{% for k in ['rain','temp','rh','logger'] %}<input name="{{k}}" value="{{r[k] if r[k] is not none else ''}}" placeholder="{{k}}">{% endfor %}<button>Save</button></form>{% if request.role=='admin' %}<form method="post" action="/delete/{{r.id}}" onsubmit="return confirm('Delete this reading?')"><input type="hidden" name="csrf" value="{{session.csrf}}"><button>Delete reading</button></form>{% endif %}'''),r=r,stations=ST)
@app.route('/delete/<int:i>',methods=['POST'])
def delete(i):
 if request.role!='admin':abort(403)
 with db() as c:c.execute('delete from readings where id=?',(i,));c.execute('insert into audit(actor,action) values(?,?)',(session['user'],f'Delete {i}'))
 return redirect('/key-in')
@app.route('/users',methods=['POST'])
def users():
 if request.role!='admin':abort(403)
 f=request.form
 if f['role'] not in ['admin','editor','viewer'] or len(f['password'])<12 or (f['name']==session['user'] and f['role']!='admin'):abort(400)
 with db() as c:c.execute('insert or replace into users values(?,?,?)',(f['name'],generate_password_hash(f['password']),f['role']))
 return redirect('/admin')
@app.route('/export')
def export():
 q,a=filters()
 def stream():
  with db() as c:
   out=io.StringIO();w=csv.writer(out);w.writerow(['ID','Station','Timestamp','Rain','Temp','RH','Logger','Source']);yield out.getvalue()
   for r in c.execute('select * from readings'+q,a):
    out.seek(0);out.truncate();w.writerow(r);yield out.getvalue()
 return Response(stream(),mimetype='text/csv',headers={'Content-Disposition':'attachment; filename=weather.csv'})
if __package__:
 from .modules import register_modules
else:
 from modules import register_modules
register_modules(app,db,BASE,PERIODS,current_period)

if __name__=='__main__':
 import sys,webbrowser
 from werkzeug.serving import make_server
 from urllib.request import urlopen
 url='http://127.0.0.1:5051'
 if '--open' in sys.argv:
  try:
   with urlopen(url+'/login',timeout=2) as response:
    if b'PPRP MRV Portal' in response.read():
     webbrowser.open(url)
     sys.exit(0)
  except OSError:
   pass
 server=make_server('127.0.0.1',5051,app,threaded=True)
 print('PPRP MRV Portal',url,flush=True)
 if '--open' in sys.argv:
  webbrowser.open(url)
 server.serve_forever()
