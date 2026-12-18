if __package__:
    from .inspection_scan import register_scans, attachment
else:
    from inspection_scan import register_scans, attachment
from datetime import date
import json
import sqlite3
from flask import abort, flash, redirect, request, session, url_for

UNITS=('MRV','Forest Protection','Biodiversity','HSS','Community Development')
OPTIONS={
    'location':('Field','Office','Store'),
    'unit':UNITS,
    'condition':('Good','Fair','Needs repair','Damaged','Missing','Retired'),
    'battery':('Yes','No'),
    'software':('Working','Update needed','Faulty','Not tested'),
    'cable':('Present','Missing','Not checked'),
    'cable_state':('Good','Faulty','Not tested'),
}
COLUMNS=('code','name','serial','received','purchase','place','remarks','logger_id',*OPTIONS)
CHECKS=('location','unit','condition','place','battery','software','cable','cable_state')
RESULTS=('Pass','Follow-up required','Fail')


def create_assets(c):
    c.execute("""create table if not exists mrv_assets(
        id integer primary key,code text unique collate nocase,name text not null,serial text default '',
        received text default '', purchase text default '',place text default '',remarks text default '',
        location text default '',unit text default '',condition text default '',battery text default '',
        software text default '',cable text default '',cable_state text default '',
        source_page integer,source_row integer unique,cost text,version integer default 1)""")
    if 'logger_id' not in {row[1] for row in c.execute('pragma table_info(mrv_assets)')}:
        c.execute("alter table mrv_assets add column logger_id text not null default ''")
    c.execute("create unique index if not exists unique_logger on mrv_assets(logger_id collate nocase) where logger_id<>''")
    c.execute('''create table if not exists logger_source(
        serial text primary key, position integer, sector text, piezo text, raw_id text)''')
    c.execute("""create table if not exists mrv_inspections(
        id integer primary key,asset integer not null references mrv_assets(id),
        inspected text not null,officer text not null,result text not null,notes text,
        snapshot text not null,actor text not null)""")
    c.execute("create table if not exists mrv_documents(inspection integer primary key,ext text,data blob,digest text unique)")
    c.execute("""create table if not exists mrv_batteries(
        asset integer references mrv_assets(id),changed text,actor text,primary key(asset,changed))""")


def valid_date(value):
    if not value:
        return ''
    try:
        d=date.fromisoformat(value)
    except ValueError:
        abort(400,'Check the date.')
    if d>date.today():
        abort(400,'Recorded events cannot be in the future.')
    return d.isoformat()


def register_assets(app,db,page):
    with db() as c:
        create_assets(c)

    register_scans(app,db,page,OPTIONS,RESULTS)

    @app.get('/assets')
    def assets():
        year=request.args.get('year',date.today().year,type=int)
        if not 1900<=year<=9999:
            abort(400)
        with db() as c:
            rows=[dict(r) for r in c.execute("""select a.*,l.raw_id,l.sector,l.piezo,
                (select max(changed) from mrv_batteries where asset=a.id) changed,
                (select result from mrv_inspections where asset=a.id and substr(inspected,1,4)=?
                order by inspected desc,id desc limit 1) outcome
                from mrv_assets a left join logger_source l on l.serial=a.serial order by a.code is null,a.code""",(str(year),))]
            unmatched=c.execute('''select * from logger_source l where not exists
                (select 1 from mrv_assets a where a.serial=l.serial) order by position''').fetchall()
        for r in rows:
            acquired=r['purchase'] or r['received']
            r['audit']=r['outcome'] or ('Not due' if acquired and int(acquired[:4])>year else 'Pending')
        return page(asset_mode='register',rows=rows,unmatched=unmatched,options=OPTIONS,year=year,results=RESULTS)

    @app.route('/assets/<int:key>',methods=['GET','POST'])
    @app.route('/assets/<int:key>/inspect',methods=['GET','POST'])
    def asset_item(key):
        inspect=request.path.endswith('/inspect')
        if inspect and not key:
            abort(404)
        if request.role=='viewer' and (not key or inspect or request.method=='POST'):
            abort(403)
        with db() as c:
            old=c.execute('select * from mrv_assets where id=?',(key,)).fetchone()
            if key and not old:
                abort(404)
            a=dict(old) if old else dict.fromkeys(COLUMNS,'')
            history=[dict(r,info=json.loads(r['snapshot'])) for r in c.execute(
                'select *,exists(select 1 from mrv_documents where inspection=mrv_inspections.id) as attached from mrv_inspections where asset=? order by inspected desc,id desc',(key,))]
            batteries=c.execute('select * from mrv_batteries where asset=? order by changed desc',(key,)).fetchall()
            source=c.execute('select * from logger_source where serial=?',(a['serial'],)).fetchone()
            def render(error=''):
                if error and request.form.get('scanned'):
                    return {'error':error},400
                return page(asset_mode='inspect' if inspect else 'edit',a=a,options=OPTIONS,key=key,
                            history=history,logger_source=source,batteries=batteries,results=RESULTS,today=date.today().isoformat(),error=error)
            if request.method=='GET':
                return render()
            f=request.form
            if f.get('intent')!='save':
                abort(400)
            if key and f.get('version')!=str(old['version']):
                abort(409,'This record changed. Reopen it before saving.')
            for k in CHECKS if inspect else COLUMNS:
                a[k]=f.get(k,a[k] if k=='logger_id' else '').strip()
            a['code']=a['code'] or None
            if not a['name'] or not (a['code'] or a['serial']):
                return render('Enter the item name and an asset number or serial number.')
            if not a['code'] and c.execute('select 1 from mrv_assets where serial=? and id<>?',(a['serial'],key)).fetchone():
                return render('This serial number already exists.')
            for k,values in OPTIONS.items():
                if a[k] and a[k] not in values:
                    abort(400)
            for k in ('received','purchase'):
                a[k]=valid_date(a[k])
            if a['cable']!='Present':
                a['cable_state']=''
            changed=valid_date(f.get('changed',''))
            if changed and a['battery']!='Yes':
                return render('Select Yes for battery use before recording a replacement.')
            if changed and batteries and any(b['changed']==changed for b in batteries):
                return render('A battery replacement is already recorded for this date.')
            if inspect:
                inspected=valid_date(f.get('inspected',''))
                officer=f.get('officer','').strip()
                result=f.get('result','')
                if not inspected or not officer or result not in RESULTS or not a['condition']:
                    return render('Enter the inspection date, inspector, condition and audit result.')
                if changed and changed>inspected:
                    return render('Replacement date cannot be later than inspection.')
                if 'ROG' in a['name'].upper() and (not a['software'] or not a['cable'] or
                        (a['cable']=='Present' and not a['cable_state'])):
                    return render('Complete the ROG software and cable checks.')
            scan=None
            if inspect and f.get('scanned'):
                import hashlib
                if not request.files.get('scan') or f.get('review')!='yes':
                    return render('Confirm the asset and original scan before saving.')
                try:
                    scan,ext=attachment(request.files['scan'])
                except ValueError as exc:
                    return render(str(exc))
                digest=hashlib.sha256(scan).hexdigest()
                if c.execute('select 1 from mrv_documents where digest=?',(digest,)).fetchone():
                    return render('This file is already recorded. Check inspection history.')
            actor=session['user']
            try:
                if key:
                    # Keep earlier inspections as history without rolling current status back.
                    historical=inspect and history and inspected<history[0]['inspected']
                    updates=[] if historical else [k+'=?' for k in COLUMNS]
                    values=[] if historical else [a[k] for k in COLUMNS]
                    updates.append('version=version+1')
                    if not c.execute('update mrv_assets set '+','.join(updates)+' where id=? and version=?',
                                     (*values,key,old['version'])).rowcount:
                        abort(409)
                else:
                    key=c.execute('insert into mrv_assets('+','.join(COLUMNS)+') values('+','.join('?' for k in COLUMNS)+')',
                                  [a[k] for k in COLUMNS]).lastrowid
            except sqlite3.IntegrityError:
                return render('Asset number or logger ID already exists. Check the register.')
            if inspect:
                snapshot={k:a[k] for k in CHECKS}
                if f.get('number'):
                    snapshot['number']=f['number']
                entry=c.execute('insert into mrv_inspections(asset,inspected,officer,result,notes,snapshot,actor) values(?,?,?,?,?,?,?)',
                          (key,inspected,officer,result,f.get('notes',''),json.dumps(snapshot),actor))
                if scan:
                    c.execute('insert into mrv_documents values(?,?,?,?)',(entry.lastrowid,ext,scan,digest))
            if changed:
                c.execute('insert into mrv_batteries values(?,?,?)',(key,changed,actor))
            action='Inspection' if inspect else 'Asset'
            c.execute('insert into audit(actor,action) values(?,?)',(actor,f'MRV {action} saved #{key}'))
        if scan:
            return {'url':f'/assets/{key}'}
        flash(action+' saved.')
        return redirect(f'/assets/{key}')
