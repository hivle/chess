// Drawing, sound and engine helpers for the web version (see app.js).
// They stand in for what pygame gives the desktop game: filled shapes, a pixel
// font that is never smoothed, sound effects, and a place to run the AI
// without freezing the page.
'use strict';

const ChessDraw = (function () {
  const fl = Math.floor;
  // [r, g, b] or [r, g, b, a 0-255] -> a CSS colour
  const css = (c) => (c.length === 4 ? `rgba(${c[0]},${c[1]},${c[2]},${c[3] / 255})` : `rgb(${c[0]},${c[1]},${c[2]})`);

  function makeCanvas(w, h) {
    const canvas = document.createElement('canvas');
    canvas.width = Math.max(1, fl(w));
    canvas.height = Math.max(1, fl(h));
    return canvas;
  }

  // ------------------------------------------------------------------ shapes

  class Painter {
    constructor(ctx) { this.ctx = ctx; }

    roundedPath(x, y, w, h, radius) {
      const ctx = this.ctx, r = Math.max(0, Math.min(radius, w / 2, h / 2));
      ctx.beginPath();
      ctx.moveTo(x + r, y);
      ctx.arcTo(x + w, y, x + w, y + h, r);
      ctx.arcTo(x + w, y + h, x, y + h, r);
      ctx.arcTo(x, y + h, x, y, r);
      ctx.arcTo(x, y, x + w, y, r);
      ctx.closePath();
    }

    rect(colour, x, y, w, h, radius = 0) {
      const ctx = this.ctx;
      ctx.fillStyle = css(colour);
      if (radius <= 0) ctx.fillRect(x, y, w, h);
      else { this.roundedPath(x, y, w, h, radius); ctx.fill(); }
    }

    // A border drawn inside the rectangle, `width` pixels thick
    outline(colour, x, y, w, h, width, radius = 0) {
      const ctx = this.ctx;
      ctx.strokeStyle = css(colour);
      ctx.lineWidth = width;
      this.roundedPath(x + width / 2, y + width / 2, w - width, h - width, Math.max(0, radius - width / 2));
      ctx.stroke();
    }

    circle(colour, cx, cy, r) {
      const ctx = this.ctx;
      ctx.fillStyle = css(colour);
      ctx.beginPath();
      ctx.arc(cx, cy, Math.max(0, r), 0, Math.PI * 2);
      ctx.fill();
    }

    // A circle's edge, `width` pixels thick, inside radius r
    ring(colour, cx, cy, r, width) {
      const ctx = this.ctx;
      ctx.strokeStyle = css(colour);
      ctx.lineWidth = width;
      ctx.beginPath();
      ctx.arc(cx, cy, Math.max(0, r - width / 2), 0, Math.PI * 2);
      ctx.stroke();
    }

    polygon(colour, points) {
      const ctx = this.ctx;
      ctx.fillStyle = css(colour);
      ctx.beginPath();
      points.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y)));
      ctx.closePath();
      ctx.fill();
    }

    lines(colour, points, width) {
      const ctx = this.ctx;
      ctx.strokeStyle = css(colour);
      ctx.lineWidth = width;
      ctx.lineCap = 'butt';
      ctx.lineJoin = 'miter';
      ctx.beginPath();
      points.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y)));
      ctx.stroke();
    }

    blit(image, x, y) { this.ctx.drawImage(image, fl(x), fl(y)); }
  }

  // -------------------------------------------------------------- pixel font
  // The game's font builds letters from squares 1/10 of the text height. Text
  // is drawn at a multiple of 10 pixels, with no smoothing, so the squares
  // always join up; sizes under 20 are drawn at 10 and scaled up in whole
  // steps. (The same rules as PixelFont in ui_common.py.)

  const FAMILY = 'ChessPixel';
  const GRID = 10;
  // How pygame spaces the font at each size (font_metrics.js, from make_font_metrics.py):
  // every letter is placed with it, so text is exactly as wide as in the desktop game
  const METRICS = window.CHESS_FONT_METRICS || {};
  const measure = makeCanvas(1, 1).getContext('2d');
  const rendered = new Map();   // text drawn before, so each frame only copies pictures

  class PixelFont {
    constructor(size) {
      if (size >= 2 * GRID) {
        this.native = Math.max(2, Math.round(size / GRID)) * GRID;
        this.scale = 1;
      } else {
        this.native = GRID;
        this.scale = Math.max(1, size / GRID);
      }
      this.metrics = METRICS[this.native] || null;
      this.nativeHeight = this.metrics ? this.metrics.height : Math.round(this.native * 1.12);
      this.ascent = this.metrics ? this.metrics.ascent : Math.round(this.native * 0.91);
    }

    scaled(n) { return Math.max(1, Math.round(n * this.scale)); }

    // Width of one character at the native size: `last` = it ends the text
    charWidth(char, last) {
      const m = this.metrics;
      const known = m && (last ? m.last[char] : m.advance[char]);
      if (known !== undefined && known !== null && known !== false) return known;
      measure.font = `${this.native}px ${FAMILY}`;
      return Math.round(measure.measureText(char).width);
    }

    nativeWidth(text) {
      let width = 0;
      for (let i = 0; i < text.length; i++) width += this.charWidth(text[i], i === text.length - 1);
      return Math.max(1, width);
    }

    size(text) { return [this.scaled(this.nativeWidth(text)), this.scaled(this.nativeHeight)]; }
    getHeight() { return this.scaled(this.nativeHeight); }

    // The text as a picture (a canvas) in the given colour
    render(text, colour) {
      const key = `${this.native}|${this.scale}|${colour.join(',')}|${text}`;
      let picture = rendered.get(key);
      if (picture) return picture;
      const w = this.nativeWidth(text), h = this.nativeHeight;
      const plain = makeCanvas(w, h);
      const ctx = plain.getContext('2d', { willReadFrequently: true });
      ctx.font = `${this.native}px ${FAMILY}`;
      ctx.textBaseline = 'alphabetic';
      ctx.fillStyle = '#000';
      let pen = 0;
      for (let i = 0; i < text.length; i++) {   // letter by letter, at pygame's spacing
        ctx.fillText(text[i], pen, this.ascent);
        pen += this.charWidth(text[i], false);
      }
      // No smoothing: every pixel is either the colour or nothing
      const pixels = ctx.getImageData(0, 0, w, h);
      const data = pixels.data;
      for (let i = 0; i < data.length; i += 4) {
        const on = data[i + 3] >= 128;
        data[i] = colour[0]; data[i + 1] = colour[1]; data[i + 2] = colour[2];
        data[i + 3] = on ? 255 : 0;
      }
      ctx.putImageData(pixels, 0, 0);
      picture = this.scale === 1 ? plain : scaled(plain, 0, 0, w, h, this.scaled(w), this.scaled(h));
      if (rendered.size > 3000) rendered.clear();
      rendered.set(key, picture);
      return picture;
    }
  }

  function loadFont(url) {
    const face = new FontFace(FAMILY, `url(${url})`);
    return face.load().then((loaded) => { document.fonts.add(loaded); rendered.clear(); });
  }

  function loadImage(url) {
    return new Promise((resolve, reject) => {
      const image = new Image();
      image.onload = () => resolve(image);
      image.onerror = () => reject(new Error("couldn't load " + url));
      image.src = url;
    });
  }

  // Part of a picture scaled to w x h without smoothing, choosing pixels the
  // way pygame's transform.scale does (so both versions of the game match)
  function scaled(source, sx, sy, sw, sh, w, h) {
    const from = makeCanvas(sw, sh).getContext('2d', { willReadFrequently: true });
    from.drawImage(source, sx, sy, sw, sh, 0, 0, sw, sh);
    const input = from.getImageData(0, 0, sw, sh).data;
    const canvas = makeCanvas(w, h);
    const ctx = canvas.getContext('2d');
    const output = ctx.createImageData(w, h);
    for (let y = 0; y < h; y++) {
      const row = fl(y * sh / h) * sw;
      for (let x = 0; x < w; x++) {
        const src = (row + fl(x * sw / w)) * 4, dst = (y * w + x) * 4;
        output.data[dst] = input[src]; output.data[dst + 1] = input[src + 1];
        output.data[dst + 2] = input[src + 2]; output.data[dst + 3] = input[src + 3];
      }
    }
    ctx.putImageData(output, 0, 0);
    return canvas;
  }

  // A tile of the sprite sheet (6 columns x 2 rows) scaled to size x size
  function scaledTile(sheet, column, row, size) {
    const tileW = fl(sheet.width / 6), tileH = fl(sheet.height / 2);
    return scaled(sheet, column * tileW, row * tileH, tileW, tileH, size, size);
  }

  // ------------------------------------------------------------------ sounds
  // The same files as the desktop game (made by make_sounds.py). Browsers only
  // allow sound after a click or key press, so the first sounds wait for one.

  const SOUND_NAMES = ['move', 'capture', 'castle', 'check', 'promote', 'end'];

  function soundForMove(notation) {
    if (/[+#]/.test(notation)) return 'check';
    if (notation.includes('=')) return 'promote';
    if (notation.startsWith('O-O')) return 'castle';
    return notation.includes('x') ? 'capture' : 'move';
  }

  class Sounds {
    constructor(folder) {
      this.enabled = true;
      this.played = [];       // names asked for, newest last (the tests look at this)
      this.folder = folder;
      this.context = null;
      this.buffers = {};
    }

    // Call from a click or key press: starts the audio and fetches the files
    unlock() {
      if (this.context) {
        if (this.context.state === 'suspended') this.context.resume();
        return;
      }
      const AudioContext = window.AudioContext || window.webkitAudioContext;
      if (!AudioContext) return;
      try {
        this.context = new AudioContext();
      } catch (error) {
        return;
      }
      for (const name of SOUND_NAMES) {
        fetch(`${this.folder}/${name}.mp3`)
          .then((response) => response.arrayBuffer())
          .then((bytes) => new Promise((resolve, reject) => this.context.decodeAudioData(bytes, resolve, reject)))
          .then((buffer) => { this.buffers[name] = buffer; })
          .catch(() => { /* this sound stays silent */ });
      }
    }

    play(name) {
      if (!this.enabled) return;
      this.played.push(name);
      if (this.played.length > 20) this.played.shift();
      const buffer = this.buffers[name];
      if (!this.context || !buffer) return;
      try {
        const source = this.context.createBufferSource();
        source.buffer = buffer;
        source.connect(this.context.destination);
        source.start();
      } catch (error) { /* no sound device: stay silent */ }
    }
  }

  // ------------------------------------------------------------------ engine
  // Searches run in the engine's Web Worker, so the page keeps drawing while
  // the AI thinks. If the worker can't be used, the page's own engine searches.

  class Engine {
    constructor(api, workerUrl) {
      this.api = api;
      this.waiting = new Map();   // request id -> {resolve, request}
      this.nextId = 1;
      this.state = 'loading';     // 'loading', 'ready' or 'failed'
      this.requests = 0;
      try {
        this.worker = new Worker(workerUrl);
        this.worker.onmessage = (event) => {
          const message = event.data;
          if ('ready' in message) {
            if (message.ready) this.state = 'ready';
            else this.fail();
            return;
          }
          const entry = this.waiting.get(message.id);
          if (entry) {
            this.waiting.delete(message.id);
            entry.resolve(message);
          }
        };
        this.worker.onerror = () => this.fail();
      } catch (error) {
        this.worker = null;
        this.state = 'failed';
      }
    }

    fail() {
      this.state = 'failed';
      for (const [id, entry] of this.waiting) {   // answer what was already asked, on the page
        this.waiting.delete(id);
        entry.resolve(this.searchHere(entry.request));
      }
    }

    searchHere(request) {
      const game = this.api.create();
      try {
        if (!this.api.replay(game, request.moves, request.fen)) return { id: request.id, ok: false };
        return Object.assign(this.api.search(game, request.limits), { id: request.id, ok: true });
      } finally {
        this.api.free(game);
      }
    }

    // moves: [[from, to, 'q'], ...] from the starting position; fen: the position.
    // Resolves with {ok, from, to, promotion, score, depth, ...}.
    search(moves, fen, limits) {
      const request = { id: this.nextId++, moves, fen, limits };
      this.requests++;
      return new Promise((resolve) => {
        if (this.state === 'failed') {
          setTimeout(() => resolve(this.searchHere(request)), 20);   // after this frame is drawn
        } else {
          this.waiting.set(request.id, { resolve, request });
          this.worker.postMessage(request);
        }
      });
    }
  }

  return { fl, css, makeCanvas, Painter, PixelFont, loadFont, loadImage, scaledTile,
           Sounds, soundForMove, SOUND_NAMES, Engine };
})();
