// Drives VACORE Studio like a user: create, build, apply, see error, repair, explain.
const { chromium } = require('playwright');
const out = process.argv[2] || 'e2e-shots', base = `http://127.0.0.1:${process.argv[3] || 3017}/`;
const step = (m) => console.log('✔', m);
require('fs').mkdirSync(out, { recursive: true });

(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1600, height: 1000 }, deviceScaleFactor: 1 });
  const pageErrors = [];
  page.on('pageerror', e => { if (!/actualizr/.test(e.message)) pageErrors.push(e.message); });
  // Only the studio itself counts: the preview iframe is expected to show the app's own errors.
  const fromPreview = u => (u || '').includes('/preview/');
  page.on('console', m => { if (m.type() === 'error' && !fromPreview(m.location().url)) pageErrors.push('console: ' + m.text() + ' @ ' + m.location().url); });
  page.on('response', r => { if (r.status() >= 400 && !fromPreview(r.url())) pageErrors.push('http ' + r.status() + ' ' + r.url()); });
  page.on('dialog', d => d.accept());
  await page.goto(base);
  await page.waitForFunction(() => document.getElementById('health').textContent.includes('v0.2.0'));
  step('Studio loaded: ' + await page.textContent('#health'));

  await page.click('#newProject');
  await page.fill('#newName', 'Calculadora de propinas');
  await page.click('#newForm button[type=submit]');
  await page.waitForFunction(() => document.getElementById('notice').textContent.includes('Proyecto creado'));
  step('Project created: ' + (await page.textContent('#root')));
  if (await page.inputValue('#mode') !== 'builder') throw Error('mode should be builder');

  await page.fill('#objective', 'Una calculadora de propinas');
  if (await page.inputValue('#model') !== 'qwen2.5-coder:3b') throw Error('model not selected');
  await page.click('#run');
  await page.waitForFunction(() => document.getElementById('runState').textContent === 'Completado');
  const changes = await page.$$eval('#changes .change-row', r => r.map(x => x.textContent));
  step('Build completed, changes: ' + changes.length);
  if (changes.length !== 3) throw Error('expected 3 changes');
  const lesson1 = await page.textContent('#lesson');
  if (!lesson1.includes('Paso a paso') || !lesson1.includes('DOM')) throw Error('lesson missing');
  step('Tutor lesson rendered');
  await page.screenshot({ path: out + '/1-construido.png' });

  await page.click('#applyAll');
  await page.waitForFunction(() => [...document.querySelectorAll('#changes .state')].every(s => s.textContent === 'aplicado'));
  step('All changes applied');
  await page.waitForFunction(() => document.getElementById('consoleCount').textContent.startsWith('2'), null, { timeout: 8000 });
  const logs = await page.$$eval('#console .log', l => l.map(x => x.textContent));
  step('Preview console: ' + JSON.stringify(logs));
  if (!logs.some(l => l.includes('actualizr'))) throw Error('ReferenceError not captured');
  if (!logs.some(l => l.includes('Bloqueado por la vista previa'))) throw Error('external fetch was not blocked');
  if (await page.isDisabled('#repair')) throw Error('repair should be enabled');
  await page.screenshot({ path: out + '/2-error.png' });

  await page.click('#repair');
  await page.waitForFunction(() => document.getElementById('runState').textContent === 'Completado' && document.getElementById('lesson').textContent.includes('Recibí'));
  step('Repair run: ' + (await page.textContent('#lesson .answer-text')));
  await page.click('#applyAll');
  await page.waitForFunction(() => document.getElementById('consoleCount').textContent.startsWith('0') && document.getElementById('console').textContent.includes('Página cargada'), null, { timeout: 8000 });
  const frame = page.frameLocator('#preview');
  await frame.locator('#total').fill('80');
  await frame.locator('#pct').fill('15');
  const propina = await frame.locator('#propina').textContent(), pagar = await frame.locator('#pagar').textContent();
  step(`App works after repair: propina=${propina}, total=${pagar}`);
  if (propina !== '12.00' || pagar !== '92.00') throw Error('wrong calculation');

  // The generated app must not reach VACORE's API or the parent page.
  const isolation = await page.evaluate(() => {
    const f = document.getElementById('preview');
    try { return f.contentWindow.document ? 'parent can read frame (bad)' : 'ok'; } catch { return 'isolated'; }
  });
  step('Preview isolation: ' + isolation);
  if (isolation !== 'isolated') throw Error('preview not isolated');

  await page.click('text=app.js');
  await page.waitForFunction(() => document.getElementById('fileName').textContent === 'app.js');
  await page.evaluate(() => { const e = document.getElementById('editor'); const i = e.value.indexOf("document.getElementById('total').addEventListener"); e.focus(); e.setSelectionRange(i, i + 60); });
  await page.click('#explainSel');
  await page.waitForFunction(() => document.getElementById('lesson').textContent.includes('Seleccionaste'));
  step('Explain selection: ' + (await page.textContent('#lesson h4 + p')));
  await page.screenshot({ path: out + '/3-tutor.png' });

  // After a reload the latest run (here: the explanation) must come back instead of an empty tutor panel.
  await page.reload();
  await page.waitForFunction(() => document.getElementById('lesson').textContent.includes('Seleccionaste'), null, { timeout: 8000 });
  step('Reload restores the last run in the Tutor panel');

  if (pageErrors.length) throw Error('Studio page errors: ' + pageErrors.join(' | '));
  step('No errors in the studio page itself');

  const hi = await browser.newPage({ viewport: { width: 1600, height: 1000 }, deviceScaleFactor: 2 });
  hi.on('dialog', d => d.accept());
  await hi.goto(base);
  await hi.waitForFunction(() => document.getElementById('runState') && document.getElementById('tree').textContent.includes('app.js'));
  await hi.selectOption('#mode', 'builder');
  await hi.fill('#objective', 'Una calculadora de propinas');
  await hi.click('text=app.js');
  await hi.frameLocator('#preview').locator('#total').fill('80');
  await hi.frameLocator('#preview').locator('#pct').fill('15');
  await hi.click('#ask', { trial: true });
  await page.waitForTimeout(300);
  await hi.screenshot({ path: out + '/vacore-studio.png' });
  await browser.close();
  console.log('E2E OK');
})().catch(e => { console.error('E2E FAILED:', e.message); process.exit(1); });
