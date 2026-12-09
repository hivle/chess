// Loads the WebAssembly engine from a built site in Node and makes it search,
// to check the build before it is published.   node selftest.js build_web/site
'use strict';
const fs = require('fs');
const path = require('path');

const site = process.argv[2];
const loader = fs.readdirSync(site).find((f) => /^chess_engine_[0-9a-f]+\.js$/.test(f));
if (!loader) { console.error('no chess_engine_*.js in ' + site); process.exit(1); }

// The loader is built for a Web Worker: give it the things it expects there
globalThis.self = globalThis;
globalThis.importScripts = () => {};
globalThis.location = { href: 'file://' + path.resolve(site) + '/' + loader };
const source = fs.readFileSync(path.join(site, loader), 'utf8');
const createChessEngine = new Function(source + '; return createChessEngine;')();

// The loader fetches its .wasm file like a browser would: answer from the folder
const wasm = fs.readFileSync(path.join(site, loader.replace(/\.js$/, '.wasm')));
globalThis.fetch = async () => new Response(wasm, { headers: { 'Content-Type': 'application/wasm' } });

createChessEngine({ wasmBinary: wasm }).then((engine) => {
  const check = (name, ok, detail) => {
    console.log((ok ? 'ok   ' : 'FAIL ') + name + (detail ? ' ' + detail : ''));
    if (!ok) process.exitCode = 1;
  };
  check('version', engine._ce_abi_version() === 1);
  const game = engine._ce_new();
  check('perft(3) = 8902', Number(engine._ce_perft(game, 3)) === 8902);
  // struct ce_limits: max_depth, time_ms, max_nodes (64-bit), tie_margin, seed
  const limits = engine._malloc(24), out = engine._malloc(40);
  for (let i = 0; i < 6; i++) engine.HEAP32[(limits >> 2) + i] = 0;
  engine.HEAP32[limits >> 2] = 4;
  const found = engine._ce_search(game, limits, out);
  const from = engine.HEAP32[out >> 2], to = engine.HEAP32[(out + 4) >> 2], depth = engine.HEAP32[(out + 16) >> 2];
  const name = (i) => 'abcdefgh'[i % 8] + (8 - Math.floor(i / 8));
  check('search finds a move', found === 1 && from >= 0 && depth === 4, `(${name(from)}${name(to)}, depth ${depth})`);
  engine._ce_free(game);
  console.log(process.exitCode ? 'SELFTEST FAILED' : 'SELFTEST PASSED');
}).catch((error) => { console.error(error); process.exit(1); });
