'use strict';
const test = require('node:test'); const assert = require('node:assert');
const lib = require('../lib');

test('extrae el token de la página y rechaza basura', () => {
  assert.strictEqual(lib.extractToken('<meta name="vacore-token" content="' + 'ab12'.repeat(16) + '">'), 'ab12'.repeat(16));
  assert.strictEqual(lib.extractToken('<meta name="vacore-token" content="__VACORE_TOKEN__">'), null);
  assert.strictEqual(lib.extractToken(''), null);
  assert.strictEqual(lib.extractToken(undefined), null);
});
test('elige el python del .venv si existe y respeta lo configurado', () => {
  assert.strictEqual(lib.pythonFor('/r', 'mi-python'), 'mi-python');
  assert.strictEqual(lib.pythonFor('/r', '', 'linux', () => true), '/r/.venv/bin/python');
  assert.strictEqual(lib.pythonFor('/r', '', 'linux', () => false), 'python3');
  assert.strictEqual(lib.pythonFor('C:\\v', '', 'win32', () => true), 'C:\\v\\.venv\\Scripts\\python.exe');
  assert.strictEqual(lib.pythonFor('C:\\v', '', 'win32', () => false), 'python');
});
test('argumentos del servidor: siempre --embed y --no-browser, y --data solo si se configura', () => {
  assert.deepStrictEqual(lib.serverArgs({ port: 3015, dataPath: '' }), ['start.py', '--port', '3015', '--no-browser', '--embed']);
  assert.deepStrictEqual(lib.serverArgs({ port: 3016, dataPath: 'C:\\x\\s.sqlite3' }).slice(-2), ['--data', 'C:\\x\\s.sqlite3']);
});
test('puertos y nombres', () => {
  assert.ok(lib.validPort(3015)); assert.ok(!lib.validPort(80)); assert.ok(!lib.validPort('3015')); assert.ok(!lib.validPort(70000));
  assert.strictEqual(lib.projectName('C:\\Users\\m\\App\\'), 'App'); assert.strictEqual(lib.projectName('/home/u/app'), 'app');
});
test('la página del webview solo puede incrustar el servidor local y no ejecuta scripts propios', () => {
  const h = lib.webviewHtml(3015, 'abc');
  assert.match(h, /frame-src http:\/\/127\.0\.0\.1:3015;/); assert.match(h, /default-src 'none'/); assert.doesNotMatch(h, /<script/);
});
