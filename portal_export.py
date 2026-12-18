from pathlib import Path
import os,json,sqlite3,contextlib
from datetime import datetime
from pprp.piezo import stations,add_map_features
root=Path(__file__).resolve().parent/'pprp'
periods={'MR1':('2024-08-01','2025-01-31'),'MR2':('2025-02-01','2026-01-31'),'MR3':('2026-02-01','2027-01-31')}
def export(out):
    def load(name): return json.loads((root/name).read_text(encoding='utf8'))
    with contextlib.closing(sqlite3.connect((root/'weather.db').as_uri()+'?mode=ro',uri=True)) as c:
        c.row_factory=sqlite3.Row
        c.execute('begin')
        def rows(sql,args=()): return [tuple(r) for r in c.execute(sql,args)]
        data=dict(version='portal1',generated=datetime.now().isoformat(timespec='seconds'),periods=periods,
            weather=rows("""select substr(dt,1,7),station,round(sum(rain),2),round(avg(temp),2),round(avg(rh),2),count(*),
                sum(rain is null or temp is null or rh is null) from readings group by 1,2 order by 1,2"""),
            levels=rows("select substr(dt,1,7),point,method,round(avg(level),2),count(*) from pz_series group by 1,2,3 order by 1,2"),
            manual=rows("select point,dt,level from pz_series where method='Manual' order by dt desc"),
            sites=[r[0] for r in rows("select point from pz_sites union select point from pz_series order by 1")],
            assets=rows("""select code,name,logger_id,place,unit,condition,purchase,
               (select max(inspected) from mrv_inspections where asset=a.id) from mrv_assets a order by code"""),
            grm=rows("""select substr(received,1,7),count(*),sum(lower(trim(json_extract(fields,'$[1]'))) like 'closed%')
                from grm_cases where received glob '????-??-??' group by 1 order by 1"""),
            project=load('project.json'),jps=load('jps.json'),points={},summary={})
        original=data['project'].pop('pz')
        for mr,(start,end) in periods.items():
            bundle={'pz':original}
            add_map_features(bundle,stations(c,start,end),mr)
            data['points'][mr]=bundle['pz']
            data['summary'][mr]=rows("""select station,count(*),round(sum(rain),2),round(avg(temp),2),round(avg(rh),2),
            sum(rain is null or temp is null or rh is null) from readings where dt>=? and dt<? group by station""",(start,end+'Z'))
    out.mkdir(parents=True,exist_ok=True)
    tmp=out/'portal.tmp'
    tmp.write_text(json.dumps(data,allow_nan=False,separators=(',',':')),encoding='utf8')
    tmp.replace(out/'portal.json')
    print('Portal snapshot:',(out/'portal.json').stat().st_size,'bytes',len(data['assets']),'assets',len(data['grm']),'GRM months')
if __name__=='__main__':
    export(Path(os.environ['OneDriveCommercial'])/'MRV-Portal/Portal')
