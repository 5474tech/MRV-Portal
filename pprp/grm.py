if __package__:
    from .storage import DATA
else:
    from storage import DATA
if __package__:
    from .grm_documents import available, generate, STAGES, letter
else:
    from grm_documents import available, generate, STAGES, letter
import calendar
import io
import json
import re
from collections import Counter
from datetime import date, datetime
from pathlib import Path

from flask import abort, flash, redirect, request, send_file, session, url_for

FILES = DATA / 'grm_files'
FILES.mkdir(exist_ok=True)
FIELDS = json.loads((Path(__file__).resolve().parent / 'grm_files' / 'fields.json').read_text()) + ['Village / agency (verified)', 'Reporting channel', 'GRM stage',
    'Received by', 'Verified postal address', 'Team contact', 'Mediator name and contact',
    'Agreed process, venue and reference', 'Approved signatory']
GROUPS = [('Registration',0,10),('Acknowledgement',10,12),('Investigation (for eligible grievances only)',12,20),
          ('Response',20,24),('Close out',24,31),('Reporting & correspondence',31,len(FIELDS))]
MONTHS = ['Jan – Mar','Apr – Jun','Jul – Sep','Oct – Dec']
ARCHIVE = {1:0,2:1,3:1}


def create_tables(c):
    c.execute("""create table if not exists grm_cases(
        id integer primary key, ref text unique collate nocase, received text not null,
        fields text not null, version integer not null default 1)""")
    c.execute("""create table if not exists grm_notes(
        year integer, quarter integer, notes text, primary key(year,quarter))""")


def import_register(c, source):
    import openpyxl
    book = openpyxl.load_workbook(source,read_only=True,data_only=True)
    try:
        sheet = book['Grievance Register']
        if [x.value.strip() for x in sheet[6][:31]] != FIELDS[:31]:
            raise ValueError('Unexpected register format')
        count = 0
        for row in sheet.iter_rows(min_row=8,max_col=31,values_only=True):
            if not row[0]:
                continue
            fields = [v.date().isoformat() if isinstance(v,datetime) else
                      str(v) if v is not None else '' for v in row] + ['']*(len(FIELDS)-31)
            if not isinstance(row[2], datetime):
                fields[2] = datetime.strptime(fields[2].strip(),'%d/%m/%Y').date().isoformat()
            fields[0] = fields[0].strip()
            count += c.execute('insert into grm_cases(ref,received,fields) values(?,?,?) on conflict(ref) do nothing',
                               (fields[0],fields[2],json.dumps(fields))).rowcount
        return count
    finally:
        book.close()


def period():
    year=request.args.get('year',date.today().year,type=int)
    q=request.args.get('quarter',(date.today().month-1)//3+1,type=int)
    if not 1900<=year<=9998 or q not in range(1,5):
        abort(400)
    return year,q


def snapshot(c,year,q):
    start=date(year,3*q-2,1).isoformat()
    end=date(year+int(q==4),q%4*3+1,1).isoformat()
    cases=[]
    for key,raw in c.execute('select id,fields from grm_cases order by received desc,id desc'):
        f=json.loads(raw)
        status='Closed' if f[1].strip().lower().startswith('closed') else 'Open'
        eligibility=re.search(r'\b(ineligible|not eligible|eligible|eligble)\b',f[9].lower())
        category=('Eligible' if eligibility[0] in ('eligible','eligble') else 'Ineligible') if eligibility else 'Review'
        cases.append(dict(id=key,f=f,status=status,category=category))
    selected=[r for r in cases if start<=r['f'][2]<end]
    prev_start=date(year-int(q==1),(q-2)%4*3+1,1).isoformat()
    previous=sum(prev_start<=r['f'][2]<start for r in cases)
    opened=[r for r in cases if r['status']=='Open']
    notes=c.execute('select notes from grm_notes where year=? and quarter=?',(year,q)).fetchone()
    return dict(year=year,quarter=q,months=MONTHS,selected=selected,cases=cases,
                previous=previous,opened=opened,closed=sum(r['status']=='Closed' for r in selected),
                resolved=sum(r['f'][23].strip().lower().startswith('yes') for r in selected),
                public=sum('public comment' in r['f'][5].lower() for r in selected),
                archived=ARCHIVE.get(q) if year==2026 else None,
                notes=json.loads(notes[0]) if notes else ['']*3)


def register_grm(app,db,page):
    with db() as c:
        create_tables(c)

    def admin():
        if request.role!='admin':
            abort(403)

    @app.after_request
    def private_grm(response):
        if request.path.startswith('/grm'):
            response.headers['Cache-Control']='private, no-store'
        return response

    @app.get('/grm')
    def grm():
        year,q=period()
        with db() as c:
            data=snapshot(c,year,q)
        files=sorted(f.name for f in FILES.iterdir() if f.suffix in ('.pdf','.docx'))
        return page(**data,files=files,columns=FIELDS[:31],sections=GROUPS[:5])

    @app.get('/grm/files/<name>')
    def grm_file(name):
        admin()
        if name not in [f.name for f in FILES.iterdir() if f.suffix in ('.pdf','.docx')]:
            abort(404)
        return send_file(FILES/name,as_attachment=True)

    @app.get('/grm/case/<int:key>/document/<kind>')
    def case_document(key,kind):
        admin()
        with db() as c:
            row=c.execute('select fields from grm_cases where id=?',(key,)).fetchone()
        if not row:
            abort(404)
        fields=json.loads(row[0])
        fields.extend(['']*(len(FIELDS)-len(fields)))
        if not any(FILES.glob('4. Complaint*.docx')): abort(404,'Private templates not installed.')
        if kind not in available(fields):
            abort(404)
        return send_file(generate(kind,fields),as_attachment=True,
                         download_name=f'GRM-{key}-{kind}-draft.docx')

    @app.route('/grm/case/<int:key>',methods=['GET','POST'])
    def grm_case(key):
        admin()
        with db() as c:
            row=c.execute('select fields,version from grm_cases where id=?',(key,)).fetchone()
            if key and not row:
                abort(404)
            fields=json.loads(row[0]) if row else ['']*len(FIELDS)
            fields.extend(['']*(len(FIELDS)-len(fields)))
            version=row[1] if row else 0
            if request.method=='GET':
                if not key:
                    fields[1]='Open'
                    fields[2]=date.today().isoformat()
                drafts=available(fields)
                preview=[]
                if key and any(FILES.glob('4. Complaint*.docx')):
                    preview=[p.text for p in letter(next(iter(drafts)),fields).paragraphs]
                return page(stages=STAGES,drafts=drafts,preview=preview,fields=fields,labels=FIELDS,groups=GROUPS,version=version,key=key)
            if request.form.get('confirmed_save')!='yes':
                abort(400, 'Case not saved. Reload the form and confirm Save.')
            fields=[request.form.get(f'f{i}',fields[i]) for i in range(len(FIELDS))]
            fields[0]=fields[0].strip()
            try:
                received=date.fromisoformat(fields[2])
            except ValueError:
                abort(400)
            if fields[32] not in ('','GRM box','Hotline','Other'):
                abort(400)
            if not fields[0] or not fields[1].lower().startswith(('open','closed')) or not fields[5].strip() or not fields[7].strip():
                abort(400)
            if c.execute('select 1 from grm_cases where ref=? and id!=?',(fields[0],key)).fetchone():
                return page(stages=STAGES,drafts=available(fields),fields=fields,labels=FIELDS,groups=GROUPS,version=request.form['version'],key=key,error='Case number already exists.')
            values=(fields[0],received.isoformat(),json.dumps(fields))
            if key:
                if not c.execute('update grm_cases set ref=?,received=?,fields=?,version=version+1 where id=? and version=?',
                                 (*values,key,request.form['version'])).rowcount:
                    abort(409)
            else:
                key=c.execute('insert into grm_cases(ref,received,fields) values(?,?,?)',values).lastrowid
            c.execute('insert into audit(actor,action) values(?,?)',(session['user'],f'GRM save #{key}'))
        flash('Case saved. Your document drafts are ready.')
        return redirect(url_for('grm_case',key=key))

    @app.post('/grm/notes')
    def grm_notes():
        admin()
        year,q=period()
        notes=[request.form[f'n{i}'] for i in range(3)]
        with db() as c:
            c.execute('insert or replace into grm_notes values(?,?,?)',(year,q,json.dumps(notes)))
            c.execute('insert into audit(actor,action) values(?,?)',(session['user'],f'GRM notes {year} Q{q}'))
        flash('Quarterly notes saved.')
        return redirect(url_for('grm',year=year,quarter=q))

    @app.get('/grm/report')
    def grm_report():
        admin()
        year,q=period()
        with db() as c:
            data=snapshot(c,year,q)
        if not any(FILES.glob('Report GRM Q3*.docx')): abort(404,'Private templates not installed.')
        return send_file(report(data),as_attachment=True,download_name=f'GRM-{year}-Q{q}-draft.docx')

    @app.get('/grm/register.xlsx')
    def grm_excel():
        admin()
        from openpyxl import Workbook
        from openpyxl.styles import Alignment,PatternFill,Font
        book=Workbook()
        s=book.active
        s.title='Grievance Register'
        s.freeze_panes='D7'
        s['A1']='PPRP Grievance Register · Confidential'
        for number,(label,start,stop) in enumerate(GROUPS[:5],1):
            s.merge_cells(start_row=5,end_row=5,start_column=start+1,end_column=stop)
            header=s.cell(5,start+1,f'{number}. {label}')
            header.fill=PatternFill('solid',fgColor='0A3327')
            header.font=Font(color='FFFFFF',bold=True)
        s.row_dimensions[6].height=85
        with db() as c:
            rows=[FIELDS[:31]]+[json.loads(x[0])[:31] for x in c.execute('select fields from grm_cases order by received,id')]
        for i,row in enumerate(rows,6):
            for j,value in enumerate(row,1):
                cell=s.cell(i,j,value)
                cell.data_type='s'
                cell.alignment=Alignment(wrap_text=True,vertical='top')
                if i==6:
                    s.column_dimensions[cell.column_letter].width=26
                    cell.fill=PatternFill('solid',fgColor='134E39')
                    cell.font=Font(color='FFFFFF',bold=True)
        s.auto_filter.ref=f'A6:AE{s.max_row}'
        out=io.BytesIO()
        book.save(out)
        out.seek(0)
        return send_file(out,as_attachment=True,download_name='PPRP-GRM-register.xlsx')


def report(data):
    from copy import deepcopy
    from docx import Document
    from docx.shared import Cm, Pt, RGBColor
    from docx.enum.section import WD_ORIENT
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.enum.text import WD_ALIGN_PARAGRAPH

    source=Document(next(FILES.glob('Report GRM Q3*.docx')))
    doc=Document()
    doc.styles['Normal'].font.name='Arial'
    doc.styles['Normal'].font.size=Pt(10)
    for style in ('Heading 1','Heading 2'):
        doc.styles[style].font.color.rgb=RGBColor.from_string('145C42')
    year,q=data['year'],data['quarter']
    label=f'Q{q} {year}'
    interval=f'{calendar.month_name[q*3-2]} – {calendar.month_name[q*3]} {year}'
    selected=data['selected']
    n=len(selected)
    delta=n-data['previous']

    def layout(landscape=False):
        sec=doc.sections[-1]
        sec.orientation=WD_ORIENT.LANDSCAPE if landscape else WD_ORIENT.PORTRAIT
        sec.page_width,sec.page_height=(Cm(29.7),Cm(21)) if landscape else (Cm(21),Cm(29.7))
        sec.left_margin=sec.right_margin=Cm(1.8)
        sec.top_margin=sec.bottom_margin=Cm(2)
    layout()
    # Copy only cover formatting and logo, never old cases, embedded evidence or approvals.
    for i,original in enumerate(source.paragraphs[:13]):
        if i==2:
            doc.add_picture(str(FILES/'logo.bin'),width=source.inline_shapes[0].width)
            doc.paragraphs[-1].alignment=WD_ALIGN_PARAGRAPH.CENTER
        else:
            para=doc.add_paragraph()
            if original._p.pPr is not None:
                props=deepcopy(original._p.pPr)
                for section in props.xpath('./w:sectPr'):
                    props.remove(section)
                para._p.append(props)
            run=para.add_run(interval if i==12 else original.text)
            if original.runs and original.runs[0]._r.rPr is not None:
                run._r.insert(0,deepcopy(original.runs[0]._r.rPr))
    doc.add_paragraph(f'{label}   •   CONFIDENTIAL DRAFT').alignment=WD_ALIGN_PARAGRAPH.CENTER
    doc.add_section()
    sec=doc.sections[-1]
    sec.header.is_linked_to_previous=False
    sec.footer.is_linked_to_previous=False
    sec.header.paragraphs[0].text='Grievances Redress Mechanism (GRM)     /     Enggang (Pekan) Sdn. Bhd.'
    footer=sec.footer.paragraphs[0]
    footer.text=f'PPRP   •   {label}   •   Draft for review     |     '
    page=OxmlElement('w:fldSimple')
    page.set(qn('w:instr'),'PAGE')
    footer._p.append(page)

    def table(headers,rows,widths=None):
        t=doc.add_table(rows=0,cols=len(headers))
        t.style='Table Grid'
        t.autofit=False
        if widths:
            for col,width in zip(t.columns,widths):
                col.width=Cm(width)
        for i,row in enumerate([headers,*rows]):
            tr=t.add_row()
            if not i:
                tr._tr.get_or_add_trPr().append(OxmlElement('w:tblHeader'))
            for j,(cell,value) in enumerate(zip(tr.cells,row)):
                if widths:
                    cell.width=Cm(widths[j])
                para=cell.paragraphs[0]
                para.paragraph_format.space_after=Pt(3)
                run=para.add_run(str(value))
                run.font.size=Pt(9)
                if not i:
                    shade=OxmlElement('w:shd')
                    shade.set(qn('w:fill'),'174937')
                    cell._tc.get_or_add_tcPr().append(shade)
                    run.bold=True
                    run.font.color.rgb=RGBColor.from_string('FFFFFF')

    def channel(r):
        f=r['f']
        if f[32]:
            return f[32]
        value=f[5].lower().strip()
        if 'grm box' in value or 'complaint box' in value or 'suggestion box' in value:
            return 'GRM box'
        if 'hotline' in value or 'helpline' in value:
            return 'Hotline'
        return 'Other'

    headings=[source.paragraphs[i].text.strip() for i in [26,28,35,37,39,42,45,50,52,56,65]]
    doc.add_heading('TABLE OF CONTENTS',1)
    for text in headings:
        doc.add_paragraph(text.replace('\t','   '))
    doc.add_page_break()
    doc.add_heading(headings[0],1)
    doc.add_paragraph(f'This report summarises complaints and other entries received by PPRP during {interval}, the channels used, actions taken and current outcomes. It identifies improvements for future grievance handling.')
    doc.add_heading(headings[1],1)
    for p in source.paragraphs[29:35]:
        doc.add_paragraph(p.text,'List Bullet')
    doc.add_heading(headings[2],1)
    eligible=sum(r['category']=='Eligible' for r in selected)
    ineligible=sum(r['category']=='Ineligible' for r in selected)
    doc.add_paragraph(f'{interval}: {n} register entries received, including {data["public"]} public comments. Eligibility screening based on register wording: {eligible} eligible, {ineligible} ineligible and {n-eligible-ineligible} requiring review.')
    doc.add_paragraph(f'{data["closed"]} currently marked closed, {n-data["closed"]} open and {data["resolved"]} explicitly marked resolved. Current status may differ from quarter-end status.')
    if data['archived'] is not None:
        doc.add_paragraph(f'Review against the original {label} report ({data["archived"]} grievances). Confirm reporting scope and channels before approval.')
    if not n:
        doc.add_paragraph('No entries in the register for this period. Confirm completeness before reporting zero grievances.')
    doc.add_section()
    layout(True)
    headers=[c.text for c in source.tables[1].rows[0].cells]
    carry=[r for r in data['opened'] if r['f'][2]<f'{year}-{3*q-2:02}-01']
    for index,group in enumerate(['GRM box','Hotline','Other']):
        doc.add_heading(headings[3+index],2)
        current=[r for r in selected if channel(r)==group]
        earlier=[r for r in carry if channel(r)==group]
        doc.add_paragraph(f'{len(current)} entries received during {interval}. Earlier cases still open: {len(earlier)}.')
        if not current and not earlier:
            continue
        rows=[]
        for i,r in enumerate(current+earlier,1):
            f=r['f']
            rows.append((i,f[2],f[31] or 'Unassigned',f[0]+' · '+f[7],
                         f[5]+'\nOfficer: '+(f[34] if len(f)>34 and f[34] else 'Not recorded'),
                         f[21] or ('Proposed: '+f[17] if f[17] else 'Not recorded'),
                         ('Carried forward · ' if r in earlier else '')+f[1]))
        table(headers,rows,[1,2.6,3.2,5.1,3.4,7.1,3.5])
    doc.add_page_break()
    doc.add_heading(headings[6],2)
    doc.add_paragraph('New register entries by village. Hotline included under other channels. Earlier open cases are excluded from this table.')
    villages=[r.cells[1].text.strip() for r in source.tables[2].rows[1:]]
    assigned=[r['f'][31].strip() or 'Unassigned' for r in selected]
    villages=list(dict.fromkeys([v for v in assigned if v not in villages]+villages))
    rows=[]
    for i,v in enumerate(villages,1):
        subset=[r for r,name in zip(selected,assigned) if name==v]
        boxes=sum(channel(r)=='GRM box' for r in subset)
        closed=sum(r['status']=='Closed' for r in subset)
        rows.append((i,v,boxes,len(subset)-boxes,closed,len(subset)-closed))
    table([c.text for c in source.tables[2].rows[0].cells],rows,[1.2,6,4.2,6.2,3.8,4.5])
    doc.add_section()
    layout()
    doc.add_heading(headings[7],1)
    doc.add_paragraph(f'Quarterly register intake moved from {data["previous"]} to {n} ({delta:+d}). Earlier cases still open: {len(carry)}. Confirm completeness of both quarters before interpreting this change.')
    counts=Counter(channel(r) for r in selected)
    if counts:
        doc.add_paragraph('Channels: '+', '.join(f'{k} ({v})' for k,v in counts.items())+'.')
        table(['Subject','Received','Resolved','Open'],[
            (subject,len(group),sum(r['f'][23].strip().lower().startswith('yes') for r in group),sum(r['status']=='Open' for r in group))
            for subject in dict.fromkeys(r['f'][7] for r in selected)
            for group in [[r for r in selected if r['f'][7]==subject]]])
    if data['notes'][0]:
        doc.add_paragraph(data['notes'][0])
    doc.add_heading(headings[8],1)
    if data['notes'][1]:
        doc.add_paragraph(data['notes'][1])
    else:
        if n-data['closed'] or carry:
            doc.add_paragraph('Review outstanding cases with assigned officers and record the next action.','List Bullet')
        if 'Unassigned' in assigned:
            doc.add_paragraph('Verify missing village or agency assignments before submission.','List Bullet')
        doc.add_paragraph('Confirm register coverage, eligibility and channel classification with the Grievance Focal Point.','List Bullet')
    doc.add_heading(headings[9],1)
    doc.add_paragraph(data['notes'][2] or f'For {interval}, the register contains {n} new entries. Of these, {data["closed"]} are marked closed and {n-data["closed"]} remain open. Confirm the final reporting scope before approval.')
    doc.add_heading(headings[10],1)
    doc.add_paragraph('Register references: '+(', '.join(r['f'][0] for r in selected) or 'None recorded')+'. Attach verified correspondence and supporting evidence before approval.')
    out=io.BytesIO()
    doc.save(out)
    out.seek(0)
    return out
