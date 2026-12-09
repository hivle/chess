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

const chessEngineApi = require(path.resolve(site, fs.readdirSync(site).find((f) => /^chess_engine_api_[0-9a-f]+\.js$/.test(f))));

createChessEngine({ wasmBinary: wasm }).then((module) => {
  const check = (name, ok, detail) => {
    console.log((ok ? 'ok   ' : 'FAIL ') + name + (detail ? ' ' + detail : ''));
    if (!ok) process.exitCode = 1;
  };
  const api = chessEngineApi(module);   // throws on a version mismatch
  const name = (i) => 'abcdefgh'[i % 8] + (8 - Math.floor(i / 8));
  const game = api.create();
  check('perft(3) = 8902', api.perft(game, 3) === 8902);
  check('opening book loaded', api.bookLines() > 50);
  check('20 legal moves at the start', api.legalAll(game).length === 20);
  const pawn = api.legalFrom(game, 52);
  check('e2 pawn: e3, e4', pawn.quiet.map(name).sort().join() === 'e3,e4' && pawn.captures.length === 0);
  check('illegal move refused', !api.move(game, 52, 28, 'q'));
  // Fool's mate
  for (const [from, to] of [[53, 45], [12, 28], [54, 38], [3, 39]]) api.move(game, from, to, 'q');
  check("fool's mate: Black wins", api.result(game) === 2 && api.inCheck(game, true) && !api.hasLegalMove(game));
  check('undo', api.revert(game) && api.result(game) === 0 && !api.whiteToMove(game));
  check('position text', api.setFen(game, '4k3/P7/8/8/8/8/8/4K3 w - - 0 1')
    && api.fen(game) === '4k3/P7/8/8/8/8/8/4K3 w - - 0 1' && api.board(game)[8] === 'P');
  check('promotion to a knight', api.move(game, 8, 0, 'n') && api.board(game)[0] === 'N');
  check('bad position refused', !api.setFen(game, 'not a position'));
  check('replay a game', api.replay(game, [[52, 36, 'q'], [12, 28, 'q']],
    'rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq e6 0 2') && api.whiteToMove(game));
  const found = api.search(game, { max_depth: 4 });
  check('search finds a move', found.from >= 0 && found.depth === 4 && found.nodes > 0,
    `(${name(found.from)}${name(found.to)}, depth ${found.depth}, ${found.nodes} positions)`);
  // The opening book
  api.replay(game, [[52, 36, 'q'], [10, 26, 'q']], '');   // 1. e4 c5
  check('opening book: the game is named', api.opening(game) === 'Sicilian Defence', `(${api.opening(game)}, ${api.bookLines()} lines)`);
  const fromBook = api.search(game, { max_depth: 4, use_book: true, seed: 7 });
  check('opening book: a move without searching', fromBook.from >= 0 && fromBook.depth === 0 && fromBook.nodes === 0,
    `(${name(fromBook.from)}${name(fromBook.to)})`);
  check('opening book: off unless asked for', api.search(game, { max_depth: 2 }).depth === 2);
  api.free(game);
  console.log(process.exitCode ? 'SELFTEST FAILED' : 'SELFTEST PASSED');
}).catch((error) => { console.error(error); process.exit(1); });
