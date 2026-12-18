"""Build a reviewed local dataset from the PPRP MR workbooks without extracting ZIP paths."""
import collections, datetime as dt, io, json, re, sqlite3, sys, zipfile
from pathlib import Path
import openpyxl
from pyproj import Transformer

ROOT=Path(__file__).resolve().parent
base=Path(sys.argv[1])
def book(pattern):
    return openpyxl.load_workbook(next(base.glob(pattern)),read_only=True,data_only=True)
def zipped(mr,prefix):
    with zipfile.ZipFile(base/f'MR{mr}.zip') as z:
        name=next(x for x in z.namelist() if Path(x).name.startswith(prefix))
        return openpyxl.load_workbook(io.BytesIO(z.read(name)),read_only=True,data_only=True)

def sector(s):
    s=re.sub('[. ]','',str(s).lower())
    return {'tgmedang':'tanjungmedang','tjmedang':'tanjungmedang','tjkelapa':'tanjungkelapa',
            'tgkelapa':'tanjungkelapa','bktbangkung':'bktbangkong','bukitbangkong':'bktbangkong',
            'pbiak':'padangbiak','pkancil':'pulaukancil','prumput':'pulaurumput','pv':'palmavalley',
            'sbangkong':'sribangkong'}.get(s,s)
def legacy(s,x):
    old=re.sub(r'^PZ\s*0*','',str(x).upper().strip())
    if old.endswith(' RSK2'):
        old=str(50+int(old.split()[0]))
    return sector(s),old
def number(v):
    return type(v) in (int,float) and abs(v)<999

mr2=book('2nd MR 2025*Manual*.xlsx')
mr3=book('3rd MR 2026*Manual*.xlsx')
master=list(zipped(2,'MR2 Manual Reading').worksheets[0].values)[3:]
lookup={legacy(r[4],r[2]):r[1] for r in master}
summary={r[1]:r for r in mr3['PZ-Summary'].values if str(r[1]).startswith('PZ_')}
flags={legacy(r[2],r[1]):r[9] for r in mr3['PZ Inside PA'].values if type(r[9])==bool}
assert len(lookup)==len(flags)==253 and len(summary)==265
geo=json.loads((ROOT/'project.json').read_text(encoding='utf8'))['pz']['features']
sites={}
for feature in geo:
    props=feature['properties']
    details=props['details']
    ref=legacy(details['Sector'],details['Old Piezom'])
    point=lookup[ref]
    assert point not in sites
    sites[point]=(point,details['Sector'],details['Old Piezom'],int(flags[ref]),summary[point][8],*feature['geometry']['coordinates'])
transform=Transformer.from_crs(3168,4326,always_xy=True)
for point,r in summary.items():
    if point not in sites:
        x,y=transform.transform(r[9],r[10])
        assert 103<x<104 and 2<y<4
        sites[point]=(point,'Palma Valley' if r[4]=='PV' else r[4],None,None,r[8],x,y)
for r in list(zipped(2,'MR2 Manual Reading')['FRIM'].values)[1:]:
    if r[0] and r[1] and r[2]:
        sites[r[0]]=(r[0],'Resak / FRIM',None,None,None,r[1],r[2])
print('sites',collections.Counter(r[3] for r in sites.values()))
legacy_coords={legacy(r[4],r[2]):transform.transform(r[6],r[7])
    for r in list(zipped(1,'Piezometer Summary')['PZ-Summary'].values)[3:]
    if r[1] is None and r[2] and r[6] and r[7]}
values={}
issues=[]
counts=collections.Counter()
def add(method,point,date,value,src):
    key=(point,date.isoformat(),method)
    value=round(value,5)
    if key in values:
        prev,old=values[key]
        if prev!=value:
            counts[(old,src,'changed')]+=1
            if old=='MR2.zip logger' and src=='Compiled logger':
                # Prefer the period-specific file where both have a valid reading.
                issues.append((*key,value,src,prev,old))
                return
            if point=='PZ_RSK063' and key[1]=='2025-04-22' and method=='Manual':
                # MR2 monthly summary confirms 24.7 cm. Second entry repeats its previous date.
                issues.append((*key,value,src,prev,old))
                return
            issues.append((*key,prev,old,value,src))
        else:
            counts[(src,'same')]+=1
    else:
        counts[(src,'new')]+=1
    values[key]=(value,src)

def manual(w,period):
    bad=collections.Counter()
    src='MR1.zip manual' if period==1 else f'MR{period} manual'
    for sheet in w.worksheets:
        if sector(sheet.title) not in {sector(x[1]) for x in sites.values()}:
            continue
        for row in sheet.values:
            old=period==1
            when=row[3 if old else 4]
            level=row[7 if old else 8]
            if not number(level):continue
            if level==0 and not any(number(x) for x in row[5 if old else 6:7 if old else 8]):
                continue
            point=lookup.get(legacy(sheet.title,row[1])) if old else str(row[1]).strip()
            if old and row[1] in sites: point=row[1]
            if not old and not row[1] and row[2] in sites: point=row[2]
            if old and not point and re.fullmatch(r'PZ *[0-9]+',str(row[1]).strip(),re.I):
                point='MR1 / '+sheet.title+' / '+row[1].strip()
                sites[point]=(point,sheet.title,row[1],None,'MR1 legacy',*legacy_coords.get(legacy(sheet.title,row[1]),(None,None)))
            if point not in sites:
                bad[(sheet.title,str(row[1]))]+=1
                continue
            if not isinstance(when,dt.datetime):
                bad['date',str(when)]+=1
                continue
            date=when.date()
            if not (dt.date(2024,8,1)<=date<dt.date(2027,2,1)):
                bad['outside',date.year]+=1
                continue
            add('Manual',point,date,level,src)
    print(src,'excluded',sum(bad.values()),bad.most_common(8))

months='jan feb mar apr may jun jul aug sep oct nov dec'.split()
def logger(w,period):
    src=f'MR{period}.zip logger' if period else 'Compiled logger'
    bad=collections.Counter()
    for sheet in w.worksheets[1:]:
        rows=list(sheet.values)
        month=0
        year=2024 if period==1 else 2025 if period==2 else rows[1][1]
        for j,raw in enumerate(rows[2][1:],1):
            if raw is not None:
                if isinstance(raw,dt.datetime):
                    year,month=raw.year,raw.month
                else:
                    m=months.index(str(raw).strip().lower()[:3].replace('mac','mar'))+1
                    if month and m<month:year+=1
                    if isinstance(rows[1][j],int) and rows[1][j] in (2024,2025,2026) and not month:
                        year=rows[1][j]
                    month=m
            # The compilation merges May/June. MR2 Data Logger splits the identical columns.
            if not period and sheet.title=='Kedondong' and j in (20,21):month=6
            point=str(rows[3][j]).strip()
            if not period and sheet.title=='Sri Kempas' and j<=24:
                # MR1 archive gives the original station numbers, with identical daily values.
                point=lookup[legacy(sheet.title,sri[3][j])]
                assert all(row[j]==ref[j] for row,ref in zip(rows[4:35],sri[4:35]))
            if point not in sites:
                point=lookup.get(legacy(sheet.title,point))
            for row in rows[4:35]:
                v=row[j]
                if not number(v):continue
                if not point or point not in sites:
                    bad['id',sheet.title,str(rows[3][j])]+=1
                    continue
                try:date=dt.date(year,month,int(row[0]))
                except (TypeError,ValueError):
                    bad['date',sheet.title,year,month]+=1
                    continue
                if period==1 and not '2024-08-01'<=date.isoformat()<'2025-02-01':continue
                if period==2 and not '2025-02-01'<=date.isoformat()<'2026-02-01':continue
                if not '2024-08-01'<=date.isoformat()<'2027-02-01':continue
                add('Logger',point,date,v*100,src)
    print(src,'excluded',sum(bad.values()),bad.most_common(10))

manual(zipped(1,'Piezometer - Water Table Level (Manual)'),1)
manual(mr2,2)
manual(mr3,3)
archive=zipped(1,'Piezometer Water Logger Compilation_MR1')
sri=list(archive['Sri Kempas'].values)
logger(archive,1)
logger(zipped(2,'MR2 Data Logger'),2)
logger(book('Piezometer Water Logger Compilation* (5).xlsx'),0)
print(counts)
for method in ('Manual','Logger'):
    points={k[0] for k in values if k[2]==method}
    print(method,len(points),collections.Counter(sites[p][3] for p in points),min(v[0] for k,v in values.items() if k[2]==method),max(v[0] for k,v in values.items() if k[2]==method))
if '--apply' in sys.argv:
    with sqlite3.connect(ROOT/'weather.db') as c:
        import piezo
        piezo.schema(c)
        c.commit()
        c.execute('begin immediate')
        c.execute("delete from pz_series where source in ('MR1.zip logger','MR2.zip logger','Compiled logger','MR1.zip manual','MR2 manual','MR3 manual')")
        c.execute("delete from pz_revisions where old_source in ('MR1.zip logger','MR2.zip logger','Compiled logger','MR1.zip manual','MR2 manual','MR3 manual')")
        c.executemany('insert or replace into pz_sites values(?,?,?,?,?,?,?)',sites.values())
        c.executemany("""insert into pz_series values(?,?,?,?,?) on conflict(point,dt,method)
            do update set level=excluded.level,source=excluded.source where pz_series.source!='CSV'""",
            [(*key,*v) for key,v in values.items()])
        c.executemany('insert or ignore into pz_revisions values(?,?,?,?,?,?,?)',issues)
