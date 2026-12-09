# PyInstaller recipe for a double-clickable Chess app on Windows, macOS and Linux.
# Build with:  pyinstaller chess.spec --noconfirm     (output goes in dist/)
# Needs: pip install pyinstaller pygame pillow   (pillow converts the PNG icon)
#
# The C++ engine goes inside the app when it has been built first:
#     python build_engine.py
# Without it the app still works, using the Python rules and AI.
import os
import sys

sys.path.insert(0, os.path.abspath('.'))
import build_engine

engine = os.path.join(build_engine.OUT_DIR, build_engine.library_name())
if os.path.isfile(engine):
    print(f"chess.spec: bundling the C++ engine: {engine}")
    binaries = [(engine, '.')]   # unpacked next to the app's other libraries (sys._MEIPASS)
else:
    print("chess.spec: C++ engine not built - this app will use the Python fallback")
    binaries = []

a = Analysis(
    ['play.py'],
    binaries=binaries,
    datas=[('style', 'style'), ('Fonts', 'Fonts')],  # images, icon and font
)
pyz = PYZ(a.pure)

if sys.platform == 'darwin':
    # macOS: a normal Chess.app bundle
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='Chess',
              console=False, icon='style/icon.png')
    coll = COLLECT(exe, a.binaries, a.datas, name='Chess')
    app = BUNDLE(coll, name='Chess.app', icon='style/icon.png',
                 bundle_identifier='io.github.hivle.chess')
else:
    # Windows / Linux: one self-contained file (Chess.exe / Chess)
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name='Chess',
              console=False, icon='style/icon.png', upx=False)
