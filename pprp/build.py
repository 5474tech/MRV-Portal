from pathlib import Path
import openpyxl,sqlite3,sys,datetime
if Path(__file__).resolve().with_name('weather.db').exists() and '--replace' not in sys.argv:
 sys.exit('Existing database protected. Use --replace after the workbook path to replace readings.')
w=openpyxl.load_workbook(sys.argv[1],read_only=True,data_only=True); c=sqlite3.connect(Path(__file__).resolve().with_name('weather.db')); c.execute('create table if not exists readings(id integer primary key, station text, dt text, rain real,temp real,rh real,logger text,source text)'); c.execute('delete from readings')
for sheet,name in [('Simpai','Simpai'),('Tg Medang & Bkt Bangkong','Bukit Bangkong')]:
 rows=w[sheet].values; next(rows); batch=[]
 for r in rows:
  if r[0] is None: continue
  batch.append((name,str(r[0]),*r[1:6]))
  if len(batch)==10000: c.executemany('insert into readings(station,dt,rain,temp,rh,logger,source) values(?,?,?,?,?,?,?)',batch); batch=[]
 c.executemany('insert into readings(station,dt,rain,temp,rh,logger,source) values(?,?,?,?,?,?,?)',batch)
c.execute('create index if not exists idx on readings(station,dt)');c.commit()
