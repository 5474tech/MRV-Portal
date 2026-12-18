from pathlib import Path
import os,sys,sqlite3,zipfile,shutil,subprocess,contextlib,tempfile
def restore(kit,dest):
    latest=max((kit.parent/'Backup-Sulit').glob('MRV-????????-??????.zip'))
    if dest.exists(): raise FileExistsError(dest)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        root=Path(tmp)/'MRV'
        with zipfile.ZipFile(kit/'MRV-Portal-ceba906.zip') as z: z.extractall(root)
        with zipfile.ZipFile(latest) as z:
            if 'weather.db' not in z.namelist(): raise RuntimeError('Missing database')
            for name in z.namelist():
                if name in ['weather.db','project.json','jps.json','inspection-template.docx','source.xlsx'] or name.startswith('grm_files/'): z.extract(name,root/'pprp')
        with contextlib.closing(sqlite3.connect(root/'pprp/weather.db')) as db:
            if db.execute('pragma quick_check').fetchone()!=('ok',): raise RuntimeError('Invalid database')
            print('Readings',db.execute('select count(*) from readings').fetchone()[0])
        for name in ['workspace.py','desktop_mrv.py','Backup-MRV.cmd']: shutil.copy2(kit/name,root)
        root.rename(dest)
if __name__=='__main__':
    kit=Path(__file__).resolve().parent
    dest=Path(os.environ['LOCALAPPDATA'])/'MRV-Workspace'
    if not dest.exists(): restore(kit,dest)
    elif not (dest/'workspace.py').exists(): raise FileExistsError(dest)
    env=dest/'.mrv-qt'
    subprocess.check_call([sys.executable,'-m','venv',str(env)])
    python=env/'Scripts/python.exe'
    subprocess.check_call([str(python),'-m','pip','install','-r',str(dest/'pprp/requirements.txt'),'PySide6>=6.12.1,<7'])
    subprocess.check_call([str(python),'-c','from PySide6.QtWebEngineWidgets import QWebEngineView; import flask'])
    for name in ['workspace.py','desktop_mrv.py','mrv_window.py','field_export.py','Update-Field.cmd','portal_export.py','Update-Portal.cmd','MRV.ico','Backup-MRV.cmd']:
        shutil.copy2(kit/name,dest/name)
    from desktop_mrv import install
    install(dest)
    print('Open MRV Workspace on Desktop.')


