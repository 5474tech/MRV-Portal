if __package__:
    from .storage import DATA
else:
    from storage import DATA
"""Local recognition of EP-F-PSM06-4 inspection scans."""
import io
import re
import threading
from datetime import datetime
from functools import lru_cache
from flask import request, abort, send_file

LIMIT=15*1024*1024
LOCK=threading.Lock()


def attachment(file):
    data=file.stream.read(LIMIT+1)
    if len(data)>LIMIT:
        raise ValueError('Maximum size is 15 MB.')
    for signature,ext in [(b'%PDF-','pdf'),(b'\xff\xd8\xff','jpg'),(b'\x89PNG\r\n\x1a\n','png')]:
        if data.startswith(signature):
            return data,ext
    raise ValueError('Use a PDF, JPG or PNG file.')


@lru_cache(maxsize=1)
def engine():
    from rapidocr import RapidOCR
    return RapidOCR(params={'EngineConfig.onnxruntime.intra_op_num_threads':3,
                            'EngineConfig.onnxruntime.inter_op_num_threads':1})


def read_page(data,ext):
    from PIL import Image,ImageOps
    if ext=='pdf':
        import pypdfium2 as pdf
        with pdf.PdfDocument(data) as doc:
            if not 1<=len(doc)<=3:
                raise ValueError('Upload one inspection form at a time (1–3 pages).')
            for page in doc:
                w,h=page.get_size()
                bitmap=page.render(scale=min(2.6,2100/max(w,h)))
                yield bitmap.to_pil().convert('RGB')
                bitmap.close()
                page.close()
    else:
        with Image.open(io.BytesIO(data)) as image:
            if image.width*image.height>48000000:
                raise ValueError('Image too large. Use a smaller scan.')
            image.thumbnail((2100,2100))
            yield ImageOps.exif_transpose(image).convert('RGB')


def recognise(data,ext):
    with LOCK:
        lines=[]
        for image in read_page(data,ext):
            result=engine()(image,text_score=0.35)
            if not result.txts:
                continue
            # Pair headings with handwriting on the same baseline.
            groups=[]
            for box,text in zip(result.boxes,result.txts):
                x,y=box.mean(axis=0)
                height=box[:,1].max()-box[:,1].min()
                if not groups or abs(groups[-1][0]-y)>height*.58:
                    groups.append((y,[]))
                groups[-1][1].append((x,text))
            for _,chunks in groups:
                lines.append(' | '.join(t for _,t in sorted(chunks)))
        return '\n'.join(lines)


def suggestions(text,rows):
    text=text.replace('：',':')
    compact=lambda v:re.sub('[^A-Z0-9]','',v.upper())
    tokens=[compact(v) for v in re.split(r'[|\n]',text)]
    matches=set()
    for row in rows:
        for key in ('serial','code','logger_id'):
            value=compact(row[key] or '')
            if len(value)>=6 and any(t.endswith(value) or t==value for t in tokens):
                matches.add(row['id'])
    fields={}
    def extract(label):
        hit=re.search(r'(?im)\b'+label+r'[ \t]*[:.\-]?[ \t]*(?:\|[ \t]*|\n)?([^|\n]+)',text)
        if not hit:
            return ''
        val=hit[1].strip(' :.')
        if re.match(r'(?i)(?:date|hours|inspection|time|signed|verify|check|equipment|last inspected|asset number|serial number|manufacturer|remarks|repair|photo|to be filled)\b',val):
            return ''
        return val
    raw=extract(r'date[ ]*inspected')
    match=re.search(r'\b(\d{1,4})[./-](\d{1,2})[./-](\d{2,4})\b',raw)
    if match:
        fmt='%Y-%m-%d' if len(match[1])==4 else '%d-%m-'+('%y' if len(match[3])==2 else '%Y')
        try:
            fields['inspected']=datetime.strptime('-'.join(match.groups()),fmt).date().isoformat()
        except ValueError:
            pass
    fields['officer']=extract(r'inspected[ ]*by')
    fields['number']=extract(r'inspection[ ]*no')
    condition=extract(r'check[ ]*physical[ ]*condition').lower()
    fields['condition']={'good':'Good','baik':'Good','fair':'Fair','damaged':'Damaged','rosak':'Damaged','needs repair':'Needs repair'}.get(condition,'')
    decision=extract(r'inspection[ ]*decision').lower()
    fields['result']={'pass':'Pass','lulus':'Pass','fail':'Fail','gagal':'Fail','follow-up required':'Follow-up required'}.get(decision,'')
    notes=[]
    for label in ['Repair Description','Check physical condition','Inspection Decision','Check functionality','Equipment Testing','Remarks']:
        value=extract(label)
        if value:
            notes.append(label+': '+value)
    fields['notes']='\n'.join(notes)
    return dict(text=text,fields=fields,matches=sorted(matches))


def register_scans(app,db,page,options,results):
    def writer():
        if request.role not in ('editor','admin'):
            abort(403)

    @app.get('/assets/inspection-template')
    def blank_inspection():
        from pathlib import Path
        writer()
        if not (DATA / 'inspection-template.docx').exists(): abort(404,'Private template not installed.')
        return send_file((DATA / 'inspection-template.docx'),as_attachment=True,
                         download_name='EP-F-PSM06-4 Equipment Inspection Form Rev.01.docx')

    @app.get('/assets/scan')
    def asset_scan():
        writer()
        with db() as c:
            items=[dict(r) for r in c.execute('select id,name,code,serial,logger_id,version,place,location,unit,battery from mrv_assets order by code')]
        return page(asset_mode='inspect',scan=True,key=0,a={},options=options,results=results,
                    items=items,today=datetime.now().date().isoformat())

    @app.post('/assets/recognise')
    def asset_ocr():
        writer()
        file=request.files.get('scan')
        if not file:
            abort(400)
        try:
            data,ext=attachment(file)
            text=recognise(data,ext)
        except ValueError as exc:
            return {'error':str(exc)},400
        except Exception:
            app.logger.exception('Inspection OCR failed')
            return {'error':'Cannot read the scan. Use a clear upright JPG, PNG or unencrypted PDF.'},422
        with db() as c:
            rows=c.execute('select id,code,serial,logger_id from mrv_assets').fetchall()
        return suggestions(text,rows),200,{'Cache-Control':'no-store'}

    @app.get('/assets/inspection/<int:key>/original')
    def asset_original(key):
        writer()
        with db() as c:
            row=c.execute('select data,ext from mrv_documents where inspection=?',(key,)).fetchone()
        if not row:
            abort(404)
        response=send_file(io.BytesIO(row[0]),download_name=f'inspection-{key}.{row[1]}',as_attachment=True)
        response.headers['Cache-Control']='private, no-store'
        return response
