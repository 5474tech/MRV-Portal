from pathlib import Path
import sqlite3,os,json,contextlib
from datetime import datetime
base=Path(__file__).resolve().parent
def export(src,out):
    with contextlib.closing(sqlite3.connect(src.as_uri()+'?mode=ro',uri=True)) as db:
        db.execute('begin')
        def rows(sql): return db.execute(sql).fetchall()
        data=dict(version=1,generated=datetime.now().isoformat(timespec="minutes"),
            sites=[x[0] for x in rows("select point from pz_sites union select point from pz_series order by 1")],
            weather=rows("select substr(dt,1,7),station,round(sum(rain),2),round(avg(temp),2),round(avg(rh),2) from readings group by 1,2 order by 1,2"),
            levels=rows("select substr(dt,1,7),point,method,round(avg(level),2) from pz_series group by 1,2,3 order by 1,2"),
            manual=rows("select point,dt,level from pz_series where method='Manual' order by dt desc"))
    out.mkdir(parents=True,exist_ok=True)
    temp=out/'dashboard.tmp'
    temp.write_text(json.dumps(data,allow_nan=False,separators=(',',':')),encoding='utf8')
    temp.replace(out/'dashboard.json')
    print(len(data['sites']), 'sites;',len(data['manual']),'manual readings;', (out/'dashboard.json').stat().st_size,'bytes')
if __name__=='__main__':
    export(base/'pprp/weather.db',Path(os.environ['OneDriveCommercial'])/'MRV-Portal/Field')
