"""Things every screen of the game shares: where files live, the pixel font, image loading."""
import os
import sys

from pygame import font, image, transform, Rect

# Where the images/font are: next to this file normally, or - inside a
# PyInstaller .exe - in the temporary folder the exe unpacks itself into
HERE = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))
# Saved games: next to the program normally; next to the .exe / Linux app when
# built (the unpack folder is deleted on exit); in Documents for the Mac .app,
# since files inside an app bundle aren't meant to be written to
if not getattr(sys, 'frozen', False):
    SAVE_DIR = HERE
elif sys.platform == 'darwin':
    SAVE_DIR = os.path.join(os.path.expanduser('~'), 'Documents')
else:
    SAVE_DIR = os.path.dirname(sys.executable)
# The clocks the menu offers, in the order a click steps through them:
# (seconds per side, seconds added to your clock after each of your moves).
# None = no clock.
CLOCK_CHOICES = [None, (5 * 60, 0), (10 * 60, 0), (3 * 60, 2), (5 * 60, 3), (10 * 60, 5)]


def clock_label(choice) -> str:
    """'Clock: off', 'Clock: 5 min', 'Clock: 5 min +3' (3 seconds a move)."""
    if not choice:
        return "Clock: off"
    base, increment = choice
    return f"Clock: {base // 60} min" + (f" +{increment}" if increment else "")


def load_images(path_to_directory):
    """Load piece images. Uses spritesheet.png if available, else individual files."""
    sheet_path = os.path.join(path_to_directory, 'spritesheet.png')
    if os.path.exists(sheet_path):
        return load_spritesheet(sheet_path)
    image_dict = {}
    for filename in os.listdir(path_to_directory):
        if filename.endswith('.png') and filename != 'spritesheet.png':
            path = os.path.join(path_to_directory, filename)
            key = filename[:-4]
            image_dict[key] = image.load(path)
    return image_dict


def load_spritesheet(path):
    """Load piece images from a sprite sheet.

    Layout: 6 columns (pawn, rook, knight, bishop, queen, king) x 2 rows (white, black)
    """
    sheet = image.load(path)
    sw, sh = sheet.get_size()
    tile_w, tile_h = sw // 6, sh // 2
    pieces_order = ['pawn', 'rook', 'knight', 'bishop', 'queen', 'king']
    images = {}
    for col, name in enumerate(pieces_order):
        white_rect = Rect(col * tile_w, 0, tile_w, tile_h)
        black_rect = Rect(col * tile_w, tile_h, tile_w, tile_h)
        images[name] = sheet.subsurface(white_rect).copy()
        images[name + '1'] = sheet.subsurface(black_rect).copy()
    return images


class PixelFont:
    """The game's pixel font, drawn so its squares always join up.

    The font builds letters from squares 1/10 of the text height. At sizes
    that aren't a multiple of 10 the squares don't land on whole pixels and
    thin gaps show through the letters. So: sizes of 20 and up snap to the
    nearest multiple of 10, and smaller text is drawn at size 10 (one pixel
    per square) and scaled up without smoothing."""
    GRID = 10
    _fonts = {}  # (path, size) -> pygame Font, shared between instances

    def __init__(self, path: str, size: int):
        if size >= 2 * self.GRID:
            native = max(2, round(size / self.GRID)) * self.GRID
            self.scale = 1.0
        else:
            native = self.GRID
            self.scale = max(1.0, size / self.GRID)
        key = (path, native)
        if key not in PixelFont._fonts:
            PixelFont._fonts[key] = font.Font(path, native)
        self.font = PixelFont._fonts[key]

    def _scaled(self, n: int) -> int:
        return max(1, round(n * self.scale))

    def render(self, text, antialias, colour):
        surf = self.font.render(text, False, colour)  # never smoothed
        if self.scale == 1.0:
            return surf
        return transform.scale(surf, (self._scaled(surf.get_width()), self._scaled(surf.get_height())))

    def size(self, text):
        w, h = self.font.size(text)
        return self._scaled(w), self._scaled(h)

    def get_height(self):
        return self._scaled(self.font.get_height())


def formatTime(seconds: float) -> str:
    seconds = max(0, int(seconds + 0.999))  # round up: show 0:00 only when it's really out
    return f"{seconds // 60}:{seconds % 60:02d}"
