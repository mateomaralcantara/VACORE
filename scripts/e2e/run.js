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
  await page.waitForFunction(() => document.getElementById('health').textContent.includes('v0.4.0'));
  step('Studio loaded: ' + await page.textContent('#health'));
  if (await page.inputValue('#provider') !== 'auto') throw Error('default provider should be auto');
  await page.selectOption('#provider', 'ollama');

  await page.click('#newProject');
  await page.fill('#newName', 'Calculadora de propinas');
  await page.click('#newForm button[type=submit]');
  await page.waitForFunction(() => document.getElementById('notice').textContent.includes('Proyecto creado'));
  const projectPath = (await page.textContent('#root')).trim();
  step('Project created: ' + projectPath);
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

  // Automatic routing. With no cloud provider ticked, everything stays on Ollama.
  await page.selectOption('#provider', 'auto');
  if (!(await page.isDisabled('#model'))) throw Error('model picker should be disabled in auto mode');
  if (await page.isHidden('#autoBox')) throw Error('auto box should be visible');
  const enabled = await page.$$eval('#autoProviders input', xs => xs.map(x => x.disabled));
  if (enabled.filter(d => !d).length !== 1) throw Error('only groq should be selectable, got ' + enabled);
  await page.selectOption('#mode', 'review');
  await page.fill('#objective', 'Revisa mi proyecto');
  await page.click('#run');
  await page.waitForFunction(() => !document.getElementById('route').hidden);  // the previous run has no route
  const local = await page.textContent('#route');
  if (!local.includes('✓ ollama') || local.includes('groq')) throw Error('auto without cloud must use only ollama: ' + local);
  step('Auto, no cloud allowed: ' + local.replace(/\s+/g, ' ').trim());

  // Allow Groq (simulated 429): the harness tries it first, then falls back to Ollama.
  await page.check('#autoProviders input:not([disabled])');
  await page.check('#consent');
  await page.click('#run');
  await page.waitForFunction(() => document.getElementById('route').textContent.includes('groq') && document.getElementById('runState').textContent.includes('Completado'));
  const routed = await page.textContent('#route');
  if (!routed.includes('✗ groq/llama-fake') || !routed.includes('✓ ollama')) throw Error('fallback route not shown: ' + routed);
  step('Auto with Groq allowed: ' + routed.replace(/\s+/g, ' ').trim());
  await page.screenshot({ path: out + '/4-auto.png' });

  // ---- Complete process: spec -> plan -> build -> REAL browser tests -> Corrector -> review -> docs -> acceptance.
  await page.selectOption('#provider', 'ollama');
  await page.click('#newProject');
  await page.fill('#newName', 'Propinas con proceso');
  await page.click('#newForm button[type=submit]');
  await page.waitForFunction(() => document.getElementById('root').textContent.includes('propinas-con-proceso'));
  await page.selectOption('#mode', 'pipeline');
  if (await page.isHidden('#autonomyBox')) throw Error('autonomy select should show for the complete process');
  if ((await page.textContent('#run')) !== 'Iniciar proceso completo') throw Error('run label');
  await page.fill('#objective', 'Una calculadora de propinas');
  await page.click('#run');
  await page.waitForFunction(() => document.querySelector('#pipe .pipe-msg')?.textContent.includes('especificación'), null, { timeout: 15000 });
  const specText = await page.textContent('#pipe');
  if (!specText.includes('Calculadora de propinas') || !specText.includes('Supuestos')) throw Error('spec not shown');
  step('Process: spec waiting for approval (' + (await page.$$eval('#pipe .chip', c => c.length)) + ' stages shown)');
  await page.screenshot({ path: out + '/5-proceso-spec.png' });
  await page.click('#pipe button:has-text("Aprobar y seguir")');
  await page.waitForFunction(() => document.querySelector('#pipe .pipe-msg')?.textContent.includes('plan'), null, { timeout: 15000 });
  step('Process: plan waiting for approval');
  await page.click('#pipe button:has-text("Aprobar y seguir")');
  // Build is auto-applied (autonomy "puntos"); the tests run in the real preview; the Corrector fixes the tip bug; then the final report.
  await page.waitForFunction(() => document.querySelector('#pipe .pill')?.textContent === 'Aceptación final', null, { timeout: 90000 });
  const rows = await page.$$eval('#pipe table.crit tr', r => r.slice(1).map(x => x.textContent));
  step('Process final report: ' + JSON.stringify(rows));
  if (rows.filter(r => r.includes('✔ pasa')).length !== 2 || !rows.some(r => r.includes('revisar tú'))) throw Error('criteria statuses wrong: ' + JSON.stringify(rows));
  const logText = await page.textContent('#pipe details pre');
  if (!/Corrector \(ronda 1\)/.test(logText) || !/Verificación en navegador: 2 fallo/.test(logText)) throw Error('the Corrector did not run after real failing tests: ' + logText);
  step('Real browser tests failed first (tip 10x), Corrector fixed it, tests passed');
  const frame2 = page.frameLocator('#preview');
  await frame2.locator('#total').fill('80'); await frame2.locator('#pct').fill('15');
  if ((await frame2.locator('#propina').textContent()) !== '12.00') throw Error('final app wrong');
  if (!(await page.textContent('#lesson')).includes('La app calcula')) throw Error('docs lesson not shown in the Tutor panel');
  await page.screenshot({ path: out + '/6-proceso-final.png' });
  await page.click('#pipe button:has-text("Aceptar proyecto")');
  await page.waitForFunction(() => document.querySelector('#pipe .pill')?.textContent === 'Terminado');
  step('Process accepted; stages: ' + (await page.$$eval('#pipe .chip.done', c => c.map(x => x.textContent).join(' > '))));
  await page.reload();
  await page.waitForTimeout(800);
  if (!(await page.isHidden('#pipe'))) throw Error('finished process should not reappear as active');

  // Practice: exercises made from the project's real code, graded by code.
  await page.selectOption('#provider', 'ollama'); await page.waitForTimeout(300);
  await page.click('.tab[data-view="practice"]');
  await page.click('#makePractice');
  await page.waitForSelector('#practiceSet .pq');
  if ((await page.$$('#practiceSet .pq')).length !== 3) throw Error('expected 3 exercises');
  if ((await page.$$eval('#practiceSet .option', xs => xs.every(x => !x.disabled))) !== true) throw Error('options should be enabled before answering');
  if ((await page.textContent('#practiceSet')).includes('El evento input se dispara')) throw Error('the explanation must stay hidden until the student answers');
  await page.click('#practiceSet .pq:first-child .option >> nth=0');
  await page.waitForSelector('#practiceSet .explain');
  await page.waitForFunction(() => document.querySelector('#practiceProgress .concept'));
  const concept = await page.textContent('#practiceProgress .concept');
  if (!/eventos/.test(concept) || !/1 resp/.test(concept)) throw Error('progress not shown: ' + concept);
  await page.screenshot({ path: out + '/7-practica.png' });
  step('Practice: exercises from real code, graded, explanation after answering, progress by concept');
  // Academy: exam shows nothing until finished, then grade + internal certificate.
  await page.click('#makeExam');
  await page.waitForFunction(() => /^Examen/.test(document.querySelector('#practiceTitle').textContent) && document.querySelectorAll('#practiceSet .pq').length === 10);
  if ((await page.$$('#practiceSet .pq')).length !== 10) throw Error('expected 10 exam questions');
  await page.click('#practiceSet .pq:first-child .option >> text=Cada vez que escribes');
  await page.waitForFunction(() => /respondidas/.test(document.querySelector('#practiceTitle').textContent));
  if (await page.$('#practiceSet .explain')) throw Error('an exam must not reveal explanations before finishing');
  if (!(await page.$eval('#practiceSet > button', b => b.disabled))) throw Error('finish must be disabled until every question is answered');
  for (let i = 2; i <= 10; i++) {
    await page.click(`#practiceSet .pq:nth-child(${i}) .option >> text=Cada vez que escribes`);
    await page.waitForFunction(n => document.querySelectorAll('#practiceSet .option.picked').length >= n, i);
  }
  await page.click('#practiceSet > button');
  await page.waitForSelector('#practiceSet .result');
  const verdict = await page.textContent('#practiceSet .result');
  if (!/(Aprobado|No aprobado)/.test(verdict)) throw Error('no verdict: ' + verdict);
  if ((await page.$$('#practiceSet .explain')).length !== 10) throw Error('explanations should appear after finishing');
  if (/^Aprobado/.test(verdict.trim())) {
    await page.fill('#certName', 'Ana Prueba');
    await page.click('#practiceSet .result .primary');
    await page.waitForSelector('#certDialog[open]');
    const cert = await page.textContent('#certBody');
    if (!/Ana Prueba/.test(cert) || !/VACORE-[0-9A-F]{12}/i.test(cert) || !/No es un título/.test(cert)) throw Error('certificate incomplete: ' + cert);
    await page.screenshot({ path: out + '/8-constancia.png' });
    await page.click('#certClose');
  }
  await page.waitForFunction(() => document.querySelector('#courseSummary').textContent.includes('conceptos'));
  step('Academy: exam hides answers until finished, graded by code, internal certificate, learning path');
  // VS Code bridge: the same handler the editor panel triggers when you pick "Explicar con el Tutor".
  await page.click('.tab[data-view="studio"]');
  await page.evaluate(() => { document.getElementById('lesson').textContent = ''; });
  await page.evaluate(([root]) => window.vacoreHostExplain({vacore: 'explain', root, path: 'app.js', text: 'const marcaVSCode = 1;'}), [projectPath]);
  await page.waitForFunction(() => document.getElementById('lesson').textContent.includes('const marcaVSCode'));
  if (await page.evaluate(() => { let bad = false; try { window.dispatchEvent(new MessageEvent('message', {data: {vacore: 'explain', root: 'x', path: 'a.js', text: 'y'}, origin: 'http://evil.example'})); } catch (e) { bad = true; } return bad; })) throw Error('unexpected throw');
  step('VS Code bridge: selection from the editor opened in the Tutor');
  // Python programs: the type selector shows the authorization to run code, and the process refuses to start without it.
  await page.click('.tab[data-view="studio"]');
  await page.selectOption('#mode', 'pipeline');
  if (!(await page.isHidden('#runCodeLabel'))) throw Error('run-code authorization should be hidden for web projects');
  await page.selectOption('#kind', 'python');
  if (!(await page.isVisible('#runCodeLabel'))) throw Error('run-code authorization should show for Python programs');
  await page.fill('#objective', 'Una calculadora en Python');
  await page.click('#run');
  await page.waitForFunction(() => /autorización para ejecutar/.test(document.getElementById('notice').textContent));
  await page.selectOption('#kind', 'web'); await page.selectOption('#mode', 'review');
  step('Python programs: type selector, authorization required to run code');
  // Folder picker: browse to a project instead of typing its path.
  const path = require('path');
  await page.click('#addProject');
  await page.fill('#projectPath', path.dirname(projectPath));
  await page.click('#browseProject');
  await page.waitForSelector('#folderList .folder-row');
  await page.click(`#folderList .folder-row:has-text("${path.basename(projectPath)}")`);
  await page.waitForFunction(p => document.getElementById('folderPath').textContent === p, projectPath);
  if (!/parece un proyecto/.test(await page.textContent('#folderUse'))) throw Error('project folder not flagged');
  await page.click('#folderUse');
  if ((await page.inputValue('#projectPath')) !== projectPath) throw Error('picker did not fill the path');
  await page.click('#closeDialog');
  step('Folder picker: browsed to the project and filled its path');
  // External agent: works on a copy, its changes arrive as pending changes for review.
  await page.click('.tab[data-view="agents"]');
  await page.waitForSelector('#agentList button:not([disabled])');
  await page.fill('#agentTask', 'Añade un comentario al final de app.js');
  await page.check('#agentConsent');
  await page.click('#agentRun');
  await page.waitForFunction(() => [...document.querySelectorAll('#changes .change-row')].some(r => /app\.js/.test(r.textContent) && !/aplicado/.test(r.textContent)), null, {timeout: 30000});
  const agentChange = await page.$$eval('#changes .change-row', r => r.map(x => x.textContent).join(' '));
  if (!/app\.js/.test(agentChange)) throw Error('the agent change did not arrive for review: ' + agentChange);
  step('External agent: ran on a copy, change staged for review');
  // Inventory: scans a folder of projects, no model involved.
  await page.click('.tab[data-view="inventory"]');
  await page.fill('#invPath', require('path').dirname(projectPath));
  await page.click('#invScan');
  await page.waitForSelector('#invRows tr');
  if (!/Conservar|Revisar|Archivar/.test(await page.textContent('#invRows'))) throw Error('inventory shows no advice');
  step('Inventory: folder scanned, advice per project');
  await page.click('.tab[data-view="studio"]');

  if (pageErrors.length) throw Error('Studio page errors: ' + pageErrors.join(' | '));
  step('No errors in the studio page itself');

  const hi = await browser.newPage({ viewport: { width: 1600, height: 1000 }, deviceScaleFactor: 2 });
  hi.on('dialog', d => d.accept());
  await hi.goto(base);
  await hi.waitForFunction(() => document.getElementById('runState') && document.getElementById('tree').textContent.includes('app.js'));
  await hi.selectOption('#provider', 'ollama');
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
