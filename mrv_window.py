from pathlib import Path
import ctypes, sys
from PySide6.QtCore import QUrl, QTimer, QStandardPaths
from PySide6.QtGui import QIcon, QShortcut, QDesktopServices
from PySide6.QtWidgets import QApplication, QMainWindow, QFileDialog, QMessageBox
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWebEngineCore import QWebEnginePage

def local(u):
    return u.scheme() == 'http' and u.host() == '127.0.0.1' and u.port() == 5051

class PortalPage(QWebEnginePage):
    def acceptNavigationRequest(self, u, kind, main):
        if not main or local(u):
            return True
        if kind == self.NavigationType.NavigationTypeLinkClicked and u.scheme() == 'https':
            QDesktopServices.openUrl(u)
        return False

class Window(QMainWindow):
    def __init__(self, icon):
        super().__init__()
        self.setWindowTitle('MRV Workspace')
        self.setWindowIcon(icon)
        self.view = QWebEngineView(self)
        self.setCentralWidget(self.view)
        page = PortalPage(self.view)
        self.view.setPage(page)
        page.newWindowRequested.connect(self.popup)
        page.profile().downloadRequested.connect(self.save)
        for key, action in [('F5',self.view.reload), ('Alt+Left',self.view.back),
                            ('Alt+Right',self.view.forward), ('F11',self.fullscreen),
                            ('Ctrl++',lambda:self.zoom(.1)), ('Ctrl+=',lambda:self.zoom(.1)),
                            ('Ctrl+-',lambda:self.zoom(-.1)), ('Ctrl+0',lambda:self.view.setZoomFactor(1))]:
            QShortcut(key,self).activated.connect(action)

    def zoom(self, delta):
        self.view.setZoomFactor(max(.5,min(3,self.view.zoomFactor()+delta)))

    def fullscreen(self):
        if self.isFullScreen(): self.showMaximized()
        else: self.showFullScreen()

    def popup(self, request):
        u=request.requestedUrl()
        if request.isUserInitiated() and u.scheme()=='https':
            QDesktopServices.openUrl(u)
        elif local(u):
            self.view.setUrl(u)

    def save(self, item):
        if not local(item.url()) and item.url().scheme() not in ('blob','data'):
            item.cancel()
            return
        folder=QStandardPaths.writableLocation(QStandardPaths.DownloadLocation)
        path,_=QFileDialog.getSaveFileName(self,'Save MRV file',str(Path(folder)/Path(item.suggestedFileName()).name))
        if not path:
            item.cancel()
            return
        item.setDownloadDirectory(str(Path(path).parent))
        item.setDownloadFileName(Path(path).name)
        item.accept()

def launch(url, base, test=False):
    if ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('Enggang.MRV.Workspace') != 0:
        raise RuntimeError('Windows app identity unavailable')
    app=QApplication(['MRV Workspace'])
    app.setApplicationName('MRV Workspace')
    icon=QIcon(str(base/'MRV.ico'))
    if icon.pixmap(32,32).isNull(): raise RuntimeError('Invalid MRV.ico')
    app.setWindowIcon(icon)
    window=Window(icon)
    if test:
        def loaded(ok):
            def verify(title):
                native=ctypes.windll.user32.SendMessageW(ctypes.c_void_p(int(window.winId())),0x7f,1,0)
                print('Loaded:',ok,'Title:',title,'Native icon:',bool(native),flush=True)
                app.exit(0 if ok and native and 'MRV' in title else 1)
            window.view.page().runJavaScript('document.title',verify)
        window.view.loadFinished.connect(loaded)
        QTimer.singleShot(25000,lambda:app.exit(2))
        window.resize(900,650)
        window.show()
    else:
        window.showMaximized()
    window.view.setUrl(QUrl(url))
    return app.exec()
