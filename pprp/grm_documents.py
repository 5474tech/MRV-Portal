if __package__:
    from .storage import DATA
else:
    from storage import DATA
from datetime import date
from pathlib import Path
import io
from docx import Document
from docx.shared import Pt

ROOT=DATA/'grm_files'
STAGES={'':'Intake / assessment','Ineligible':'Ineligible','Stage 1':'Stage 1 · Amicable resolution',
        'Stage 2':'Stage 2 · Mediation','Stage 3':'Stage 3 · Arbitration / legal action'}
LETTERS={
 'ack':('4. Complaint','MAKLUMAN PENERIMAAN ADUAN'),
 'invalid':('4. Complaint','KEPUTUSAN PENILAIAN AWAL ADUAN'),
 'stage1':('5. Grievance','PENDAFTARAN ADUAN PERINGKAT PERTAMA'),
 'stage2':('6. Grievance','PEMBERITAHUAN SIASATAN PERINGKAT DUA'),
 'stage3':('7. Grievance','PEMBERITAHUAN PERINGKAT KETIGA'),
 'closing':('8. Closing','PENUTUPAN ADUAN')}


def available(f):
    result={'ack':'Acknowledgement','intake':'Complaint form'}
    stage=f[33]
    closed=f[1].lower().startswith('closed')
    if closed:
        return {'closing':'Closing letter','feedback':'Feedback form',**result}
    if stage=='Ineligible':
        return {'invalid':'Assessment outcome',**result}
    if stage in ('Stage 1','Stage 2','Stage 3'):
        return {stage.lower().replace(' ',''):stage+' notification',
                'investigation':'Investigation report',**result}
    return result


def template(prefix):
    return Document(next(ROOT.glob(prefix+'*.docx')))


def form(kind,f):
    if kind=='investigation':
        doc=template('5. Investigation')
        mapping={(0,0):0,(0,1):2,(0,2):34,(0,3):5,(0,4):3,(0,5):4,(0,6):31,(0,7):8,
                 (1,3):9,(2,0):12,(2,2):18,(3,0):16,(3,1):15,(4,0):20,(4,4):21,
                 (6,0):29,(6,1):24}
        for (t,r),i in mapping.items():
            if f[i]:
                doc.tables[t].cell(r,1).text=f[i]
        if not f[8]:
            doc.tables[0].cell(7,1).text=f[7]
    elif kind=='feedback':
        doc=template('9. Feedback')
        doc.tables[0].cell(0,1).text=f[3]
        doc.tables[0].cell(1,1).text=f[31]
    else:
        doc=template('EP-F-CD04')
        table=doc.tables[0]
        table.cell(0,1).text=f[2]
        table.cell(0,3).text=f[0]
        table.cell(1,1).text=f[3]
        table.cell(3,1).text=f[35]
        table.cell(5,0).add_paragraph(f[8] or f[7])
    doc.sections[0].header.add_paragraph('DRAF   /   '+f[0])
    return doc


def letter(kind,f):
    prefix,subject=LETTERS[kind]
    doc=template(prefix)
    # Keep the letterhead and section layout only. Never merge old example narratives.
    body=doc._element.body
    for element in list(body):
        if not element.tag.endswith('}sectPr'):
            body.remove(element)
    def add(text,bold=False):
        p=doc.add_paragraph()
        p.paragraph_format.space_after=Pt(7)
        p.paragraph_format.line_spacing=1.1
        run=p.add_run(text)
        run.font.size=Pt(11)
        run.bold=bold
    add('DRAF UNTUK SEMAKAN     /     '+f[0]+'     /     '+date.today().strftime('%d/%m/%Y'),True)
    add((f[3] or '[Nama pengadu]')+'\n'+(f[35] or '[Alamat surat-menyurat yang disahkan]'))
    add('Tuan/Puan,')
    add(subject,True)
    received=date.fromisoformat(f[2]).strftime('%d/%m/%Y')
    add(f"Perkara di atas merujuk kepada aduan bertarikh penerimaan {received} melalui {f[5]} berkenaan {f[7]}.")
    if kind=='ack':
        add('Kami mengesahkan penerimaan aduan tuan/puan. Pihak Projek Pemulihan Tanah Gambut Pahang (PPRP) akan menilai aduan ini dan memaklumkan hasil penilaian awal kepada tuan/puan.')
        add('Sila gunakan nombor rujukan di atas untuk sebarang pertanyaan atau maklumat tambahan.')
    elif kind=='invalid':
        add('Hasil penilaian awal mendapati aduan ini tidak memenuhi kriteria mekanisme aduan PPRP.')
        add('Alasan: '+(f[9] or '[Alasan yang disahkan]'))
    elif kind=='stage1':
        add('Aduan tuan/puan telah didaftarkan untuk siasatan Peringkat 1. Pasukan aduan akan menghubungi tuan/puan untuk membincangkan penyelesaian secara bersama.')
        add('Pasukan aduan: '+(f[12] or '[Nama ahli pasukan]')+'\nMaklumat hubungan: '+(f[36] or '[Telefon atau e-mel pasukan]'))
    elif kind=='stage2':
        add('Peringkat 2 melibatkan pengantaraan pihak ketiga yang dipersetujui bersama. Butiran pengantaraan adalah seperti berikut.')
        add('Pengantara: '+(f[37] or '[Nama dan maklumat hubungan]')+'\nSesi: '+(f[38] or '[Tarikh dan tempat yang dipersetujui]'))
    elif kind=='stage3':
        add('Peringkat 3 melibatkan timbang tara atau tindakan undang-undang. Butiran berikut tertakluk pada kelulusan dan persetujuan pihak berkaitan.')
        add(f[38] or 'Kaedah: [Kaedah yang diluluskan]\nBadan timbang tara atau mahkamah: [Nama]\nRujukan dan tindakan seterusnya: [Butiran disahkan]')
    elif kind=='closing':
        add('Tarikh penutupan: '+(f[24] or '[Tarikh penutupan]'))
        add('Maklum balas dan tindakan: '+(f[21] or '[Ringkasan tindakan yang disahkan]'))
        add('Kami mengalu-alukan maklum balas tuan/puan tentang cara aduan ini dikendalikan melalui borang maklum balas yang disertakan.')
    add('Sekian, terima kasih.')
    add('Yang benar,\n\n'+(f[39] or '[Nama penandatangan yang diluluskan]')+'\nEnggang (Pekan) Sdn. Bhd.')
    return doc


def generate(kind,fields):
    fields=fields+['']*max(0,40-len(fields))
    doc=letter(kind,fields) if kind in LETTERS else form(kind,fields)
    doc.core_properties.author='PPRP'
    doc.core_properties.last_modified_by='PPRP'
    out=io.BytesIO()
    doc.save(out)
    out.seek(0)
    return out
