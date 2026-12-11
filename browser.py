#!/usr/bin/env python3
"""Браузер на Python с движком Chromium (PySide6 / QtWebEngine).

Установка: pip install PySide6
Запуск:    python browser.py

Кнопка «Приложение» создаёт отдельный .py-файл для выбранного сайта.
Такое приложение содержит собственный движок и не зависит от установленных браузеров.
"""
import importlib.util
import json
import os
import shutil
import re
import sys
from urllib.parse import quote_plus, urlparse

# Отключаем аппаратное ускорение: на многих ПК и виртуальных машинах
# из-за него страница показывается чёрным экраном. Должно стоять до создания окна.
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--disable-gpu --disable-gpu-compositing")

from PySide6.QtCore import QProcess, QSize, Qt
from PySide6.QtGui import QAction, QIcon, QPixmap
from PySide6.QtWidgets import (
    QApplication, QFileDialog, QInputDialog, QLabel, QLineEdit, QMainWindow,
    QMessageBox, QPushButton, QTabWidget, QToolBar, QVBoxLayout, QWidget,
)
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile
from PySide6.QtWebEngineWidgets import QWebEngineView

APP_NAME = "C0nnect KZ Browser"
BASE_DIR = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
ICON_PATH = os.path.join(BASE_DIR, "connect_icon.png")
LOGO_PATH = os.path.join(BASE_DIR, "connect_logo.png")
# Адрес, который открывается при нажатии на логотип внизу окна. Замените на свой сайт.
CONNECT_URL = "https://www.google.com"
DATA_DIR = os.path.join(os.path.expanduser("~"), ".pybrowser")
DOWNLOADS = os.path.join(os.path.expanduser("~"), "Downloads")


def normalize(text):
    """Адрес или поисковый запрос -> полный URL."""
    text = text.strip()
    if not text:
        return None
    if re.match(r"^[a-z]+://", text, re.I) or text.startswith("about:"):
        return text
    if " " not in text and re.search(r"\.[a-z]{2,}(/|:|$)", text, re.I):
        return "https://" + text
    return "https://www.google.com/search?q=" + quote_plus(text)


APP_TEMPLATE = '''#!/usr/bin/env python3
# Приложение, созданное в браузере. Работает само по себе.
# Запуск: python "{title}.py"   (нужен PySide6: pip install PySide6)
# Для ярлыка или exe: pyinstaller --onefile --windowed "{title}.py"
import os
import sys

from PySide6.QtWidgets import QApplication, QMainWindow
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile
from PySide6.QtWebEngineWidgets import QWebEngineView

URL = {url!r}
TITLE = {title!r}
DATA_DIR = os.path.join(os.path.expanduser("~"), ".pyapps", TITLE)

app = QApplication(sys.argv)
os.makedirs(DATA_DIR, exist_ok=True)

profile = QWebEngineProfile(TITLE, app)
profile.setPersistentStoragePath(os.path.join(DATA_DIR, "storage"))
profile.setCachePath(os.path.join(DATA_DIR, "cache"))

view = QWebEngineView()
view.setPage(QWebEnginePage(profile, view))
view.titleChanged.connect(lambda t: win.setWindowTitle(t or TITLE))
view.load(URL)

win = QMainWindow()
win.setWindowTitle(TITLE)
win.resize(1100, 760)
win.setCentralWidget(view)
win.show()

sys.exit(app.exec())
'''


# Цвета взяты из логотипа C0nnect: тёмная и светлая бирюза, белый
STYLE = """
QMainWindow, QWidget { background: #eef8f6; color: #123c39; font-size: 13px; }
QToolBar { background: #2a9d8f; border: 0; padding: 4px; spacing: 4px; }
QToolBar QToolButton { color: #ffffff; background: transparent; padding: 4px 9px;
                       border-radius: 6px; font-size: 14px; }
QToolBar QToolButton:hover { background: #3fb6a7; }
QToolBar QToolButton:disabled { color: #9fd9d2; }
QLineEdit { background: #ffffff; border: 2px solid #8fd3c9; border-radius: 8px;
            padding: 4px 10px; selection-background-color: #2a9d8f; }
QLineEdit:focus { border-color: #1f6f68; }
QTabWidget::pane { border: 0; }
QTabBar::tab { background: #cdeee9; color: #1f6f68; padding: 6px 14px;
               border-top-left-radius: 8px; border-top-right-radius: 8px; margin-right: 2px; }
QTabBar::tab:selected { background: #2a9d8f; color: #ffffff; }
QTabBar::tab:hover:!selected { background: #b5e4dd; }
QStatusBar { background: #1f6f68; color: #ffffff; }
QStatusBar QLabel { color: #ffffff; background: transparent; }
QMessageBox, QInputDialog { background: #eef8f6; }
"""


def write_pwa(url, name, target):
    """Создаёт PWA-обёртку: index.html с сайтом, manifest.json, sw.js и иконку."""
    os.makedirs(target, exist_ok=True)
    esc = lambda t: (t.replace("&", "&amp;").replace("<", "&lt;")
                     .replace(">", "&gt;").replace('"', "&quot;"))
    index = f"""<!doctype html>
<html lang="ru"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="theme-color" content="#2a9d8f">
<link rel="manifest" href="manifest.json">
<link rel="icon" href="icon.png">
<title>{esc(name)}</title>
<style>
html,body{{margin:0;height:100%;overflow:hidden;background:#fff}}
iframe{{position:absolute;inset:0;width:100%;height:100%;border:0}}
#fallback{{position:absolute;right:12px;bottom:12px;padding:8px 12px;background:#1f6f68;color:#fff;border-radius:8px;text-decoration:none;font:14px system-ui}}
</style></head><body>
<iframe src="{esc(url)}" allow="clipboard-read; clipboard-write; fullscreen; geolocation"></iframe>
<a id="fallback" href="{esc(url)}" target="_blank" rel="noopener">Открыть сайт</a>
<script>if('serviceWorker' in navigator){{navigator.serviceWorker.register('sw.js');}}</script>
</body></html>
"""
    manifest = {
        "name": name,
        "short_name": name[:12],
        "start_url": "./index.html",
        "scope": "./",
        "display": "standalone",
        "background_color": "#eef8f6",
        "theme_color": "#2a9d8f",
        "icons": [{"src": "icon.png", "sizes": "any", "type": "image/png"}],
    }
    sw = (
        "self.addEventListener('install', e => self.skipWaiting());\n"
        "self.addEventListener('activate', e => e.waitUntil(self.clients.claim()));\n"
        "self.addEventListener('fetch', e => { e.respondWith(fetch(e.request)); });\n"
    )
    with open(os.path.join(target, "index.html"), "w", encoding="utf-8") as f:
        f.write(index)
    with open(os.path.join(target, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    with open(os.path.join(target, "sw.js"), "w", encoding="utf-8") as f:
        f.write(sw)
    if os.path.exists(ICON_PATH):
        shutil.copyfile(ICON_PATH, os.path.join(target, "icon.png"))


def write_pwa(url, name, target):
    """Создаёт PWA-обёртку: index.html с сайтом, manifest.json, sw.js и иконку."""
    os.makedirs(target, exist_ok=True)

    def esc(t):
        return (t.replace("&", "&amp;").replace("<", "&lt;")
                .replace(">", "&gt;").replace('"', "&quot;"))

    index = (
        '<!doctype html>\n<html lang="ru"><head><meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">\n'
        '<meta name="theme-color" content="#2a9d8f">\n'
        '<link rel="manifest" href="manifest.json">\n'
        '<link rel="icon" href="icon.png">\n'
        f'<title>{esc(name)}</title>\n'
        '<style>\n'
        'html,body{margin:0;height:100%;overflow:hidden;background:#fff}\n'
        'iframe{position:absolute;inset:0;width:100%;height:100%;border:0}\n'
        '#fallback{position:absolute;right:12px;bottom:12px;padding:8px 12px;'
        'background:#1f6f68;color:#fff;border-radius:8px;text-decoration:none;'
        'font:14px system-ui}\n'
        '</style></head><body>\n'
        f'<iframe src="{esc(url)}" allow="clipboard-read; clipboard-write; fullscreen; geolocation"></iframe>\n'
        f'<a id="fallback" href="{esc(url)}" target="_blank" rel="noopener">Открыть сайт</a>\n'
        "<script>if('serviceWorker' in navigator){navigator.serviceWorker.register('sw.js');}</script>\n"
        '</body></html>\n'
    )
    manifest = {
        "name": name,
        "short_name": name[:12],
        "start_url": "./index.html",
        "scope": "./",
        "display": "standalone",
        "background_color": "#eef8f6",
        "theme_color": "#2a9d8f",
        "icons": [{"src": "icon.png", "sizes": "any", "type": "image/png"}],
    }
    sw = (
        "self.addEventListener('install', e => self.skipWaiting());\n"
        "self.addEventListener('activate', e => e.waitUntil(self.clients.claim()));\n"
        "self.addEventListener('fetch', e => { e.respondWith(fetch(e.request)); });\n"
    )
    with open(os.path.join(target, "index.html"), "w", encoding="utf-8") as f:
        f.write(index)
    with open(os.path.join(target, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    with open(os.path.join(target, "sw.js"), "w", encoding="utf-8") as f:
        f.write(sw)
    if os.path.exists(ICON_PATH):
        shutil.copyfile(ICON_PATH, os.path.join(target, "icon.png"))


class Browser(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.resize(1200, 800)

        # Общий профиль: куки и логины сохраняются между запусками
        self.profile = QWebEngineProfile("main", self)
        self.profile.setPersistentStoragePath(os.path.join(DATA_DIR, "storage"))
        self.profile.setCachePath(os.path.join(DATA_DIR, "cache"))
        self.profile.setPersistentCookiesPolicy(
            QWebEngineProfile.PersistentCookiesPolicy.AllowPersistentCookies)
        self.profile.downloadRequested.connect(self.on_download)

        self.tabs = QTabWidget()
        self.tabs.setTabsClosable(True)
        self.tabs.setMovable(True)
        self.tabs.setDocumentMode(True)
        self.tabs.tabCloseRequested.connect(self.close_tab)
        self.tabs.currentChanged.connect(self.on_tab_changed)
        self.setCentralWidget(self.tabs)

        self.toolbar = QToolBar("Навигация")
        self.toolbar.setMovable(False)
        self.addToolBar(self.toolbar)

        self.act_back = QAction("←", self, triggered=self.go_back)
        self.act_fwd = QAction("→", self, triggered=self.go_forward)
        self.act_reload = QAction("⟳", self, triggered=self.reload)
        self.act_new = QAction("+ Вкладка", self, triggered=lambda: self.new_tab())
        self.act_app = QAction("Приложение", self, triggered=self.make_app)
        for a in (self.act_back, self.act_fwd, self.act_reload):
            self.toolbar.addAction(a)
        self.toolbar.addSeparator()

        self.address = QLineEdit()
        self.address.setPlaceholderText("Введите адрес или запрос")
        self.address.returnPressed.connect(self.on_address_entered)
        self.toolbar.addWidget(self.address)
        self.address.setMinimumWidth(400)

        self.toolbar.addSeparator()
        self.toolbar.addAction(self.act_new)
        self.toolbar.addAction(self.act_app)

        # Логотип с лентой «browser» внизу окна
        badge = QWidget()
        layout = QVBoxLayout(badge)
        layout.setContentsMargins(4, 0, 4, 2)
        layout.setSpacing(0)
        logo = QPushButton()
        logo.setFlat(True)
        logo.setCursor(Qt.CursorShape.PointingHandCursor)
        logo.setToolTip(CONNECT_URL)
        if os.path.exists(LOGO_PATH):
            logo.setIcon(QIcon(LOGO_PATH))
            logo.setIconSize(QSize(44, 56))
        logo.clicked.connect(lambda: self.new_tab(CONNECT_URL))
        layout.addWidget(logo)
        self.statusBar().addPermanentWidget(badge)

        self.new_tab("https://www.google.com")

    # --- вкладки ---------------------------------------------------------

    def new_tab(self, url=None):
        view = QWebEngineView()
        view.setPage(QWebEnginePage(self.profile, view))
        view.urlChanged.connect(lambda u, v=view: self.on_url_changed(v, u))
        view.titleChanged.connect(lambda t, v=view: self.on_title_changed(v, t))
        view.loadStarted.connect(lambda v=view: self.on_load_started(v))
        view.loadFinished.connect(lambda ok, v=view: self.on_load_finished(v, ok))
        index = self.tabs.addTab(view, "Новая вкладка")
        self.tabs.setCurrentIndex(index)
        if url:
            view.load(normalize(url) or url)
        self.address.setFocus()
        return view

    def close_tab(self, index):
        if self.tabs.count() == 1:
            self.new_tab("https://www.google.com")
        widget = self.tabs.widget(index)
        self.tabs.removeTab(index)
        widget.deleteLater()

    def current_view(self):
        return self.tabs.currentWidget()

    def on_tab_changed(self, index):
        view = self.tabs.widget(index)
        if view is not None:
            self.address.setText(view.url().toString())

    def on_url_changed(self, view, url):
        if view is self.current_view():
            self.address.setText(url.toString())

    def on_load_started(self, view):
        if view is self.current_view():
            self.statusBar().showMessage("Загрузка…")

    def on_load_finished(self, view, ok):
        if view is self.current_view():
            if ok:
                self.statusBar().showMessage("Готово", 2000)
            else:
                self.statusBar().showMessage(
                    "Не удалось открыть страницу. Проверьте адрес и интернет-соединение.")

    def on_title_changed(self, view, title):
        index = self.tabs.indexOf(view)
        if index >= 0:
            self.tabs.setTabText(index, (title or "Вкладка")[:30])
            self.tabs.setTabToolTip(index, title)

    # --- навигация -------------------------------------------------------

    def on_address_entered(self):
        url = normalize(self.address.text())
        if url and self.current_view():
            self.current_view().load(url)

    def go_back(self):
        if self.current_view():
            self.current_view().back()

    def go_forward(self):
        if self.current_view():
            self.current_view().forward()

    def reload(self):
        if self.current_view():
            self.current_view().reload()

    def current_url(self):
        view = self.current_view()
        if view is None:
            return None
        url = view.url().toString()
        return url if url and url != "about:blank" else None

    # --- загрузки --------------------------------------------------------

    def on_download(self, item):
        os.makedirs(DOWNLOADS, exist_ok=True)
        name = item.downloadFileName()
        item.setDownloadDirectory(DOWNLOADS)
        item.setDownloadFileName(name)
        item.accept()
        self.statusBar().showMessage(f"Загрузка: {name} → {DOWNLOADS}", 5000)

    # --- приложения ------------------------------------------------------

    def make_app(self):
        url = self.current_url()
        if not url:
            QMessageBox.information(self, "Приложение", "Сначала откройте сайт.")
            return
        box = QMessageBox(self)
        box.setWindowTitle("Приложение")
        box.setText("Какое приложение создать?")
        btn_exe = box.addButton("exe для ПК", QMessageBox.ButtonRole.AcceptRole)
        btn_pwa = box.addButton("PWA для телефона", QMessageBox.ButtonRole.AcceptRole)
        box.addButton("Отмена", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        clicked = box.clickedButton()
        if clicked is btn_exe:
            self.make_exe(url)
        elif clicked is btn_pwa:
            self.make_pwa(url)

    def ask_name_and_folder(self, url, title):
        default_name = urlparse(url).hostname or "app"
        name, ok = QInputDialog.getText(self, title, "Название:", text=default_name)
        name = name.strip() if ok else ""
        if not name:
            return None, None
        folder = QFileDialog.getExistingDirectory(self, "Куда сохранить приложение")
        if not folder:
            return None, None
        return name, folder

    def make_exe(self, url):
        name, folder = self.ask_name_and_folder(url, "exe для ПК")
        if not name:
            return
        filename = re.sub(r'[\\/:*?"<>|]', "_", name) + ".py"
        path = os.path.join(folder, filename)
        with open(path, "w", encoding="utf-8") as f:
            f.write(APP_TEMPLATE.format(url=url, title=name))
        self.build_exe(path, folder, name)

    def make_pwa(self, url):
        name, folder = self.ask_name_and_folder(url, "PWA для телефона")
        if not name:
            return
        target = os.path.join(folder, re.sub(r'[\\/:*?"<>|]', "_", name) + "_pwa")
        try:
            write_pwa(url, name, target)
        except OSError as e:
            QMessageBox.warning(self, "Ошибка", f"Не удалось создать файлы:\n{e}")
            return
        QMessageBox.information(
            self, "PWA создана",
            f"Файлы сохранены в папку:\n{target}\n\n"
            "Чтобы открыть на телефоне, загрузите эту папку на хостинг с HTTPS "
            "(например, GitHub Pages), затем откройте ссылку в Chrome на Android и выберите "
            "«Установить приложение».\n\n"
            "Важно: некоторые сайты запрещают открывать себя внутри другой страницы. "
            "Для них приложение покажет кнопку «Открыть сайт».")

    def build_exe(self, script, folder, name):
        """Собирает exe из созданного приложения через PyInstaller (только на Windows)."""
        if importlib.util.find_spec("PyInstaller") is None:
            QMessageBox.information(
                self, "Приложение сохранено",
                f"Файл сохранён:\n{script}\n\n"
                "Чтобы собрать exe, установите PyInstaller:\n"
                "pip install pyinstaller\n\nи создайте приложение снова.")
            return
        self.statusBar().showMessage("Сборка exe… это может занять несколько минут")
        self.build_proc = QProcess(self)
        self.build_proc.setWorkingDirectory(folder)
        self.build_proc.finished.connect(
            lambda code, _status: self.on_build_done(code, folder, name))
        self.build_proc.start(sys.executable, [
            "-m", "PyInstaller", "--onefile", "--windowed", "--noconfirm",
            "--name", name, script,
        ])

    def on_build_done(self, code, folder, name):
        exe = os.path.join(folder, "dist", name + ".exe")
        if code == 0 and os.path.exists(exe):
            self.statusBar().showMessage("exe готов", 5000)
            QMessageBox.information(self, "Готово", f"exe собран:\n{exe}")
        else:
            self.statusBar().showMessage("Ошибка сборки exe")
            QMessageBox.warning(self, "Ошибка",
                                "Не удалось собрать exe. Проверьте, что установлен PyInstaller.")


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    if os.path.exists(ICON_PATH):
        app.setWindowIcon(QIcon(ICON_PATH))
    win = Browser()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
