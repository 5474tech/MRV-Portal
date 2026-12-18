import io
import tempfile
import unittest
from pathlib import Path
import app as weather


class UploadTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(setattr, weather, 'DATABASE', weather.DATABASE)
        weather.DATABASE = Path(folder.name)/'test.db'
        with weather.db() as c:
            c.execute('create table users(name,role)')
            c.execute('create table audit(actor,action)')
            c.execute('create table readings(id integer primary key,station,dt,rain,temp,rh,logger,source)')
            c.execute('create index idx on readings(station,dt)')
            for role in ('admin','editor','viewer'):
                c.execute('insert into users values(?,?)',(role,role))
        self.client = weather.app.test_client()

    def send(self, data, role='editor', order=''):
        with self.client.session_transaction() as sess:
            sess.update(user=role,csrf='test')
        return self.client.post('/upload-csv',data=dict(csrf='test',order=order,
            file=(io.BytesIO(data.encode()),'sample.csv')),follow_redirects=True)

    def test_upload(self):
        header = 'Plot Title: Simpai_2\n#,"Date Time, GMT+08:00","Rain, mm (LGR S/N: 1)","Temp, °C (S/N: 2)","RH, %"\n'
        data = header+'1,01/02/25 08:00:00 PM,,24,80\n2,01/13/25 08:00:00 PM,0,25,81\n'
        self.assertEqual(self.send(data,'viewer').status_code,403)
        self.assertIn(b'2 added',self.send(data).data)
        self.assertIn(b'0 added, 2 skipped',self.send(data,'admin').data)
        self.assertIn(b'Nothing imported',self.send(data+'3,01/14/25 08:00:00 PM,x,23,86\n').data)
        header = Path('static/logger-template.csv').read_text(encoding='utf-8-sig')
        sample = header+'01/02/2026 10:00,,25,80,Bakong_1\n01/02/2026 10:00,0,26,81,Bakong_1\n'
        self.assertIn(b'Choose DD/MM',self.send(sample).data)
        self.assertIn(b'2 added',self.send(sample,order='dmy').data)
        self.assertIn(b'2026-02',self.client.get('/').data)
        with weather.db() as c:
            self.assertEqual(c.execute('select count(*) from readings').fetchone()[0],4)
            self.assertEqual(tuple(c.execute('select dt,rain from readings where id=1').fetchone()),('2025-01-02 20:00:00',None))
