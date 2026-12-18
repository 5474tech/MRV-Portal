from pathlib import Path
import os,sys,subprocess,urllib.request,time,sqlite3,tempfile,zipfile,datetime,contextlib,ctypes,shutil
base=Path(__file__).resolve().parent
src=base/'pprp'
cloud=Path(os.environ.get('OneDriveCommercial') or os.environ.get('OneDrive',''))/'MRV-Portal'
url='http://127.0.0.1:5051'
def backup(folder):
    if not folder.is_dir(): raise RuntimeError('Open OneDrive Enggang and check Backup-Sulit.')
    stamp=datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
    target=folder/('MRV-'+stamp+'.zip')
    with tempfile.TemporaryDirectory() as d:
        db=Path(d)/'weather.db'
        with contextlib.closing(sqlite3.connect((src/'weather.db').as_uri()+'?mode=ro',uri=True)) as a, contextlib.closing(sqlite3.connect(db)) as b:
            a.backup(b)
            if b.execute('pragma quick_check').fetchone()!=('ok',): raise RuntimeError('Database check failed')
        temp=Path(d)/'backup.zip'
        with zipfile.ZipFile(temp,'x',zipfile.ZIP_DEFLATED,compresslevel=1) as z:
            z.write(db,'weather.db')
            for f in [src/'project.json',src/'jps.json',src/'inspection-template.docx',src/'source.xlsx',*(src/'grm_files').glob('*')]:
                if f.is_file(): z.write(f,f.relative_to(src))
        with zipfile.ZipFile(temp) as z:
            if z.testzip(): raise RuntimeError('Backup check failed')
        partial=target.with_suffix('.partial')
        shutil.copyfile(temp,partial)
        partial.rename(target)
    return target
def running():
    try:
        with urllib.request.urlopen(url+'/login',timeout=2) as r: return b'PPRP MRV Portal' in r.read()
    except OSError: return False
def main():
    if not (src/'weather.db').is_file(): raise RuntimeError('Database missing. Restore backup first.')
    folder=cloud/'Backup-Sulit'
    if '--backup' in sys.argv:
        print(backup(folder))
        return
    if not running():
        env=os.environ.copy()
        env['PPRP_DATA_DIR']=str(src)
        with open(base/'workspace.log','ab') as log:
            subprocess.Popen([sys.executable,str(src/'app.py')],cwd=src,env=env,stdout=log,stderr=log,creationflags=subprocess.CREATE_NO_WINDOW)
        for _ in range(40):
            time.sleep(.25)
            if running(): break
        else: raise RuntimeError('Cannot start portal. Check workspace.log')
    from mrv_window import launch
    test='--test-window' in sys.argv
    if not test and not any(folder.glob(datetime.date.today().strftime('MRV-%Y%m%d-*.zip'))):
        try: backup(folder)
        except Exception as exc:
            ctypes.windll.user32.MessageBoxW(None,str(exc),'MRV backup failed',48)
    result=launch(url,base,test)
    if not test and 'OneDriveCommercial' in os.environ:
        try:
            from portal_export import export
            export(cloud/'Portal')
        except Exception as exc:
            ctypes.windll.user32.MessageBoxW(None,str(exc),'MRV Portal export failed',48)
    sys.exit(result)
if __name__=='__main__':
    try: main()
    except Exception as e:
        if '--test-window' in sys.argv: raise
        ctypes.windll.user32.MessageBoxW(None,str(e),'MRV Workspace',16)
        sys.exit(1)
