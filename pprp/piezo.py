from datetime import date
import math
from flask import request,abort

def schema(c):
    c.execute('''create table if not exists pz_sites(point text primary key,sector text,old_id text,
        logger integer,status text,lon real,lat real)''')
    c.execute('''create table if not exists pz_series(point text,dt text,method text,level real,
        source text,primary key(point,dt,method))''')
    c.execute('''create table if not exists pz_revisions(point text,dt text,method text,old_value real,
        old_source text,new_value real,new_source text,unique(point,dt,method,old_value,old_source,new_value,new_source))''')
    if c.execute("select 1 from sqlite_master where name='piezometer_readings'").fetchone():
        c.execute("insert or ignore into pz_series select point,dt,'Logger',level,'CSV' from piezometer_readings")


def stations(c,start,end):
    rows=c.execute("""with reading as (
        select point, sum(method='Logger') logs,sum(method='Manual') manual,max(dt) latest
        from pz_series where dt>=? and dt<? group by point)
        select p.*,coalesce(r.logs,0) logs,coalesce(r.manual,0) manual,r.latest
        from pz_sites p left join reading r using(point)
        where (p.lon is not null and p.status is not 'MR1 legacy'
            and (p.point not between 'PZ_PKN102' and 'PZ_PKN113' or ?>='2026-02-01')) or r.latest is not null
        union all
        select point,'Other',null,null,null,null,null,logs,manual,latest from reading
        where point not in (select point from pz_sites)
        order by sector,point""",(start,end+'Z',start)).fetchall()
    result=[]
    for row in rows:
        r=dict(row)
        r['mode']='Logger' if r['logger']==1 or r['logs'] else 'Manual' if r['logger']==0 or r['manual'] else 'Unknown'
        r['flag']={1:'Yes',0:'No',None:'Unconfirmed'}[r['logger']]
        if r['logger']==0 and r['logs']:
            r['flag']='No · check logger records'
        result.append(r)
    return result


def add_map_features(bundle,items,mr):
    def token(s):
        return ''.join(str(s).lower().split())
    old={(token(f['properties']['details']['Sector']),token(f['properties']['details'].get('Old Piezom'))):f
         for f in bundle['pz']['features']}
    features=[]
    for r in items:
        if r['lon'] is None:
            continue
        prior=old.get((token(r['sector']),token(r['old_id']))) if r['old_id'] else None
        details=dict(prior['properties']['details']) if prior else {'Sector':r['sector']}
        if prior and prior['properties']['title']!=r['point']:
            details['Original SHP ID']=prior['properties']['title']
        details.update({'Water Logger (inventory)':r['flag'],mr+' logger readings':r['logs'],
                        mr+' manual readings':r['manual'],'Status':r['status'] or 'Unconfirmed'})
        features.append(dict(type='Feature',properties=dict(title=r['point'],details=details,mode=r['mode']),
                             geometry=dict(type='Point',coordinates=[r['lon'],r['lat']])))
    if features:
        bundle['pz']['features']=features
        bundle['pz']['label']='Piezometers'


def dashboard(db,page,periods,mr):
    if mr not in periods:abort(400)
    start,end=periods[mr]
    method=request.args.get('method','All')
    if method not in ('All','Manual','Logger'):abort(400)
    point=request.args.get('point','')
    sector=request.args.get('sector','')
    with db() as c:
        all_items=stations(c,start,end)
        sectors=sorted({r['sector'] for r in all_items})
        items=[r for r in all_items if not sector or r['sector']==sector]
        points=[r['point'] for r in items]
        if point and point not in points:
            point=''
        args=[start,end+'Z']
        filters=''
        if point:
            filters+=' and point=?'
            args.append(point)
        elif sector:
            filters+=' and coalesce(s.sector,\'Other\')=?'
            args.append(sector)
        if method!='All':
            filters+=' and method=?'
            args.append(method)
        data=c.execute("""with means as (
            select substr(dt,1,7) month,method,point,count(*) n,avg(level) mean,min(level) lo,max(level) hi
            from pz_series left join pz_sites s using(point) where dt>=? and dt<? """+filters+"""
            group by 1,2,3)
            select month,method,count(*),sum(n),round(avg(mean),2),round(min(lo),2),round(max(hi),2)
            from means group by 1,2 order by 1,2""",args).fetchall()
        revisions=c.execute('''select point,dt,method,old_value,old_source,new_value,new_source
            from pz_revisions where dt>=? and dt<=? order by dt,point''',(start,end)).fetchall()
        revisions=[r for r in revisions if r[0] in points and (not point or r[0]==point) and method in ('All',r[2])]
    first,last=date.fromisoformat(start),date.fromisoformat(end)
    keys=[date(i//12,i%12+1,1) for i in range(first.year*12+first.month-1,last.year*12+last.month)]
    values={(r[0],r[1]):r[4] for r in data}
    low=math.floor(min(values.values(),default=0))-1
    high=math.ceil(max(values.values(),default=0))+1
    series=[(k,color) for k,color in [('Manual','#45f79b'),('Logger','#77caff')] if method in (k,'All')]
    lines=[(k,col,[values.get((d.strftime('%Y-%m'),k)) for d in keys]) for k,col in series]
    listings={k:[r for r in items if r['logs' if k=='Logger' else 'manual'] and (not point or point==r['point'])] for k,_ in series}
    return page(piezo=True,points=points,point=point,current_mr=mr,periods=periods,sectors=sectors,sector=sector,
                revisions=revisions,listings=listings,method=method,monthly=data,series=series,months=[d.strftime('%b %y') for d in keys],
                charts=[('Mean water level','cm',low,high,lines)])
