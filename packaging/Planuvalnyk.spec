# -*- mode: python ; coding: utf-8 -*-
# Збірка: py -3.13 packaging\build.py
# Вкладення користувача (static\uploads) у збірку НЕ потрапляють — лише css, js та іконки.
import os

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
S = os.path.join(ROOT, "static")
a = Analysis(
    [os.path.join(ROOT, "tray.py")],
    pathex=[ROOT],
    binaries=[],
    datas=[(os.path.join(ROOT, "templates"), "templates"),
           (os.path.join(S, "css"), "static/css"),
           (os.path.join(S, "js"), "static/js"),
           (os.path.join(S, "fonts"), "static/fonts"),
           (os.path.join(S, "favicon.ico"), "static"),
           (os.path.join(S, "favicon.svg"), "static")],
    hiddenimports=["main", "mdio", "reminders", "pystray._win32", "uvicorn.logging", "uvicorn.loops.auto",
                   "uvicorn.protocols.http.auto", "uvicorn.protocols.websockets.auto",
                   "uvicorn.lifespan.on"],
    excludes=["numpy", "matplotlib", "PySide6", "PyQt6", "PyQt5", "pandas", "scipy",
              "IPython", "pytest", "tkinter"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="Planuvalnyk",
    icon=os.path.join(S, "favicon.ico"),
    version=os.path.join(SPECPATH, "version_info.txt"),
    console=False,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="Planuvalnyk", upx=False)
