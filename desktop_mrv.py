from pathlib import Path
import os,sys,subprocess,shutil

def install(dest):
    icon=dest/'MRV.ico'
    pythonw=dest/'.mrv-qt/Scripts/pythonw.exe'
    if not all(p.is_file() for p in (pythonw,icon,dest/'workspace.py')):
        raise RuntimeError('Missing launcher or icon')
    shutil.copy2(icon,dest/'pprp/static/MRV.ico')
    app=dest/'pprp/app.py'
    data=app.read_bytes()
    tag=b'<link rel="icon" href="/static/MRV.ico">'
    if tag not in data:
        app.write_bytes(data.replace(b'<title>PPRP MRV Portal',tag+b'<title>PPRP MRV Portal',1))
    command=r"""
$ErrorActionPreference='Stop'
$desktop=[Environment]::GetFolderPath('DesktopDirectory')
$path=Join-Path $desktop 'MRV Workspace.lnk'
$w=New-Object -ComObject WScript.Shell
$link=$w.CreateShortcut($path)
$link.TargetPath=$env:MRV_PY
$link.Arguments='"'+(Join-Path $env:MRV_DIR workspace.py)+'"'
$link.WorkingDirectory=$env:MRV_DIR
$link.IconLocation=(Join-Path $env:MRV_DIR MRV.ico)+',0'
$link.Description='MRV Workspace'
$link.Save()
$check=$w.CreateShortcut($path)
if ($check.TargetPath -ne $env:MRV_PY -or $check.IconLocation -notlike '*MRV.ico*' -or $check.Arguments -ne $link.Arguments) { throw 'Shortcut verification failed' }
$check.IconLocation
$old=Join-Path $desktop 'MRV Workspace.cmd'
if (Test-Path -LiteralPath $old) {
    $expected='start "" "'+$env:MRV_PY+'" '+$link.Arguments
    if ((Get-Content -LiteralPath $old -Raw).Trim() -eq ("@echo off"+[Environment]::NewLine+$expected)) {
        Move-Item -LiteralPath $old -Destination (Join-Path $env:MRV_DIR 'MRV-legacy.cmd.bak')
    }
}
Get-ChildItem $desktop -Filter 'MRV Workspace.*' -Name
"""
    subprocess.run(['powershell.exe','-NoProfile','-Command',command],check=True,
                   env=dict(os.environ,MRV_PY=str(pythonw),MRV_DIR=str(dest)))
if __name__=='__main__': install(Path(__file__).resolve().parent)
