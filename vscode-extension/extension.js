'use strict';
const vscode = require('vscode');
const http = require('http');
const path = require('path');
const crypto = require('crypto');
const { spawn } = require('child_process');
const lib = require('./lib');

let child = null, panel = null, status = null, out = null, loaded = Promise.resolve();

const cfg = () => {
  const c = vscode.workspace.getConfiguration('vacore');
  return { repoPath: c.get('repoPath') || '', pythonPath: c.get('pythonPath') || '', dataPath: c.get('dataPath') || '', port: c.get('port') };
};

function request(port, method, urlPath, { headers = {}, body = null } = {}) {
  return new Promise((resolve, reject) => {
    const req = http.request({ host: '127.0.0.1', port, method, path: urlPath, headers, timeout: 4000 }, res => {
      let data = ''; res.setEncoding('utf8'); res.on('data', d => data += d); res.on('end', () => resolve({ status: res.statusCode, body: data }));
    });
    req.on('timeout', () => req.destroy(new Error('timeout'))); req.on('error', reject);
    if (body) req.write(body); req.end();
  });
}

async function alive(port) {
  try { const r = await request(port, 'GET', '/api/health'); return r.status === 200 && /"ready"\s*:\s*true/.test(r.body); } catch { return false; }
}

async function startServer(c) {
  if (await alive(c.port)) return;      // ya hay uno corriendo (el que arrancaste a mano, por ejemplo)
  if (!c.repoPath) {
    const pick = await vscode.window.showInformationMessage('Indica la carpeta de VACORE (la que contiene start.py).', 'Elegir carpeta');
    if (pick !== 'Elegir carpeta') throw new Error('Falta la carpeta de VACORE.');
    const sel = await vscode.window.showOpenDialog({ canSelectFolders: true, canSelectFiles: false, openLabel: 'Esta es la carpeta de VACORE' });
    if (!sel || !sel[0]) throw new Error('Falta la carpeta de VACORE.');
    await vscode.workspace.getConfiguration('vacore').update('repoPath', sel[0].fsPath, vscode.ConfigurationTarget.Global);
    c.repoPath = sel[0].fsPath;
  }
  if (!lib.validPort(c.port)) throw new Error('El puerto de VACORE no es válido.');
  out.appendLine(`Arrancando VACORE en ${c.repoPath} (puerto ${c.port})`);
  child = spawn(lib.pythonFor(c.repoPath, c.pythonPath), lib.serverArgs(c), { cwd: c.repoPath, windowsHide: true });
  child.stdout.on('data', d => out.append(String(d))); child.stderr.on('data', d => out.append(String(d)));
  child.on('exit', code => { out.appendLine(`VACORE se detuvo (código ${code}).`); child = null; refreshStatus(false); });
  child.on('error', e => { out.appendLine('No se pudo arrancar: ' + e.message); child = null; });
  for (let i = 0; i < 40; i++) { if (await alive(c.port)) return; if (!child) break; await new Promise(r => setTimeout(r, 500)); }
  throw new Error('VACORE no respondió. Mira el panel «VACORE» en la salida para ver el motivo.');
}

// Añade la carpeta abierta como proyecto de VACORE (si ya estaba, el servidor devuelve el mismo).
async function addWorkspace(c) {
  const folder = vscode.workspace.workspaceFolders && vscode.workspace.workspaceFolders[0];
  if (!folder) return;
  const page = await request(c.port, 'GET', '/', { headers: { Host: `127.0.0.1:${c.port}` } });
  const token = lib.extractToken(page.body); if (!token) return;
  const body = JSON.stringify({ name: lib.projectName(folder.uri.fsPath), path: folder.uri.fsPath });
  const r = await request(c.port, 'POST', '/api/projects', { body, headers: { 'Content-Type': 'application/json', 'Content-Length': Buffer.byteLength(body), 'X-Vacore-Token': token, Origin: `http://127.0.0.1:${c.port}` } });
  if (r.status >= 300) out.appendLine('No se pudo añadir la carpeta abierta: ' + r.body.slice(0, 200));
}

function refreshStatus(on) {
  status.text = on ? '$(mortar-board) VACORE' : '$(circle-slash) VACORE'; status.tooltip = on ? 'VACORE está activo. Pulsa para abrir el Studio.' : 'VACORE detenido. Pulsa para arrancarlo y abrir el Studio.';
}

async function open() {
  const c = cfg();
  try {
    await vscode.window.withProgress({ location: vscode.ProgressLocation.Notification, title: 'Iniciando VACORE…' }, async () => { await startServer(c); await addWorkspace(c); });
  } catch (e) { vscode.window.showErrorMessage(e.message); return; }
  refreshStatus(true);
  if (panel) { panel.reveal(); return; }
  panel = vscode.window.createWebviewPanel('vacore', 'VACORE Studio', vscode.ViewColumn.Beside, { enableScripts: true, retainContextWhenHidden: true });
  let done; loaded = new Promise(r => { done = r; });
  panel.webview.onDidReceiveMessage(m => { if (m && m.type === 'loaded') done(); });
  panel.webview.html = lib.webviewHtml(c.port, crypto.randomBytes(16).toString('hex'));
  panel.onDidDispose(() => { panel = null; });
}

// Manda el código seleccionado (o el archivo entero) al Tutor del Studio.
async function explainSelection() {
  const ed = vscode.window.activeTextEditor, folder = vscode.workspace.workspaceFolders && vscode.workspace.workspaceFolders[0];
  if (!ed || !folder) { vscode.window.showWarningMessage('Abre un archivo dentro de una carpeta de proyecto.'); return; }
  if (ed.document.isUntitled || ed.document.isDirty) { vscode.window.showWarningMessage('Guarda el archivo primero: el Tutor lee la versión guardada.'); return; }
  let msg;
  try {
    const text = ed.selection.isEmpty ? ed.document.getText() : ed.document.getText(ed.selection);
    msg = lib.explainMessage({ root: folder.uri.fsPath, relPath: vscode.workspace.asRelativePath(ed.document.uri, false), text });
  } catch (e) { vscode.window.showWarningMessage(e.message); return; }
  await open();
  if (!panel) return;
  await Promise.race([loaded, new Promise(r => setTimeout(r, 8000))]);
  panel.webview.postMessage(msg);
}

function activate(ctx) {
  out = vscode.window.createOutputChannel('VACORE'); status = vscode.window.createStatusBarItem(vscode.StatusBarAlignment.Left, 50);
  status.command = 'vacore.open'; refreshStatus(false); status.show();
  ctx.subscriptions.push(out, status,
    vscode.commands.registerCommand('vacore.open', open),
    vscode.commands.registerCommand('vacore.explainSelection', explainSelection),
    vscode.commands.registerCommand('vacore.openExternal', async () => { const c = cfg(); try { await startServer(c); await addWorkspace(c); vscode.env.openExternal(vscode.Uri.parse(`http://127.0.0.1:${c.port}/`)); } catch (e) { vscode.window.showErrorMessage(e.message); } }),
    vscode.commands.registerCommand('vacore.stop', () => { if (child) { child.kill(); vscode.window.showInformationMessage('VACORE detenido.'); } else vscode.window.showInformationMessage('VACORE no lo arrancó esta extensión (si lo abriste a mano, ciérralo con Ctrl+C en su terminal).'); }));
  alive(cfg().port).then(refreshStatus);
}
function deactivate() { if (child) child.kill(); }
module.exports = { activate, deactivate };
