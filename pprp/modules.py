if __package__:
    from .storage import DATA
else:
    from storage import DATA
import csv
import io
import math
from datetime import date, datetime
from flask import request, abort, flash, redirect, session, render_template_string, url_for


if __package__:
    from . import piezo
else:
    import piezo

def register_modules(app, db, base, periods, current_period):
    def page(**context):
        return render_template_string(base.replace('BODY', "{% include 'modules.html' %}"), **context)

    with db() as c:
        c.execute("""create table if not exists piezometer_readings(
            point text not null, dt text not null, level real not null,
            primary key(point,dt))""")

    from pathlib import Path
    maps_ready=all((DATA / f).is_file() for f in ('project.json','jps.json'))

    with db() as c:
        piezo.schema(c)

    @app.get('/project-map')
    def project_map():
        return page(periods=periods,current_mr=current_period(),maps_ready=maps_ready,map_mode='project',title='Project Map')

    @app.get('/canal-blocks')
    def canal_blocks():
        return page(maps_ready=maps_ready,map_mode='canal',title='Canal Blocks')

    @app.get('/project-map/jps')
    def jps_data():
        if not maps_ready: abort(404)
        from flask import send_file
        from pathlib import Path
        return send_file((DATA / 'jps.json'),mimetype='application/json')

    @app.get('/project-map/data')
    def project_data():
        if not maps_ready: abort(404)
        from flask import send_file
        from pathlib import Path
        import json
        from flask import jsonify
        mr=current_period()
        if mr not in periods:abort(400)
        bundle=json.loads((DATA / 'project.json').read_text(encoding='utf8'))
        with db() as c:
            piezo.add_map_features(bundle,piezo.stations(c,*periods[mr]),mr)
        response=jsonify(bundle)
        response.headers['Cache-Control']='private, no-store'
        return response

    if __package__:
        from .grm import register_grm
        from .assets import register_assets
    else:
        from grm import register_grm
        from assets import register_assets
    register_grm(app, db, page)
    register_assets(app, db, page)

    @app.post('/piezometer/upload')
    def piezo_upload():
        file=request.files.get('file')
        if not file or not file.filename.lower().endswith('.csv'):
            abort(400)
        method=request.form.get('method','Logger')
        if method not in ('Logger','Manual'):abort(400)
        line=1
        try:
            rows=csv.DictReader(io.TextIOWrapper(file.stream,encoding='utf-8-sig',newline=''),strict=True)
            if set(rows.fieldnames or []) != {'piezometer_id','timestamp','water_level_cm'}:
                raise ValueError
            added=skipped=0
            with db() as c:
                for row in rows:
                    line=rows.line_num
                    if None in row or None in row.values():
                        raise ValueError
                    point=row['piezometer_id'].strip()
                    dt=datetime.fromisoformat(row['timestamp'].strip())
                    level=float(row['water_level_cm'])
                    if not point or len(point)>100 or dt.tzinfo or not math.isfinite(level):
                        raise ValueError
                    stamp=dt.date().isoformat() if dt.time()==datetime.min.time() else str(dt)
                    result=c.execute("insert or ignore into pz_series values(?,?,?,?,'CSV')",
                                     (point,stamp,method,level))
                    added+=result.rowcount
                    skipped+=1-result.rowcount
                if not added+skipped:
                    raise ValueError
                message=f'Piezometer CSV · {added:,} added · {skipped:,} existing timestamps skipped.'
                c.execute('insert into audit(actor,action) values(?,?)',(session['user'],message))
            flash(message)
        except (ValueError,csv.Error):
            flash(f'Invalid CSV near row {line}. Nothing saved. Check the template and date format.')
        return redirect(url_for('piezometer',mr=request.form.get('mr','MR3')))

    @app.get('/piezometer')
    def piezometer():
        return piezo.dashboard(db,page,periods,current_period())
