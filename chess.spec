# PyInstaller recipe for a double-clickable Chess app on Windows, macOS and Linux.
# Build with:  pyinstaller chess.spec --noconfirm     (output goes in dist/)
# Needs: pip install pyinstaller pygame pillow   (pillow converts the PNG icon)
import sys

a = Analysis(
    ['play.py'],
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
