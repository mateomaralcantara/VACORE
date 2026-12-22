// Se ejecuta DENTRO de un subproceso de Node, en una copia del proyecto: corre tests/*.test.js con node:test y escribe una línea JSON con los resultados.
'use strict';
const { run } = require('node:test');
const path = require('node:path');
const fs = require('node:fs');

const dir = path.join(process.cwd(), 'tests');
const files = fs.existsSync(dir) ? fs.readdirSync(dir).filter(f => f.endsWith('.test.js')).sort().map(f => path.join(dir, f)) : [];
const rows = [];
const detail = e => String((e && e.details && e.details.error && (e.details.error.message || e.details.error)) || (e && e.details && e.details.error) || '').slice(-600);

(async () => {
  const stream = run({ files, concurrency: false, timeout: 20000 });
  stream.on('test:pass', e => rows.push({ id: e.name, status: e.skip || e.todo ? 'skip' : 'ok', detail: '' }));
  stream.on('test:fail', e => rows.push({ id: e.name, status: 'fail', detail: detail(e) }));
  for await (const _ of stream) { /* consume */ }
  console.log('@@VACORE@@ ' + JSON.stringify(rows));
})().catch(e => { console.log('@@VACORE@@ ' + JSON.stringify([{ id: 'runner', status: 'error', detail: String(e && e.message || e).slice(-600) }])); });
