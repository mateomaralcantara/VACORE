// Lógica pura de la extensión (sin depender de VS Code) para poder probarla con `node --test`.
'use strict';
const path = require('path');
const fs = require('fs');

function extractToken(html) {
  const m = /<meta\s+name="vacore-token"\s+content="([0-9a-f]{16,128})"/i.exec(String(html || ''));
  return m ? m[1] : null;
}

function pythonFor(repo, configured, platform = process.platform, exists = fs.existsSync) {
  if (configured) return configured;
  const venv = platform === 'win32' ? path.win32.join(repo, '.venv', 'Scripts', 'python.exe') : path.join(repo, '.venv', 'bin', 'python');
  return exists(venv) ? venv : (platform === 'win32' ? 'python' : 'python3');
}

// Argumentos para arrancar el servidor dentro de VS Code. Siempre `--embed` y `--no-browser`.
function serverArgs(cfg) {
  const a = ['start.py', '--port', String(cfg.port), '--no-browser', '--embed'];
  if (cfg.dataPath) a.push('--data', cfg.dataPath);
  return a;
}

function validPort(p) { return Number.isInteger(p) && p >= 1024 && p <= 65535; }

function projectName(folder) { return String(folder).replace(/[\\/]+$/, '').split(/[\\/]/).pop() || 'proyecto'; }

const MAX_SELECTION = 8000;

// Mensaje que la extensión entrega al Studio cuando eliges «Explicar con VACORE». Valida antes de enviarlo.
function explainMessage({ root, relPath, text, question }) {
  const rel = String(relPath || '').replace(/\\/g, '/');
  if (!rel || rel.startsWith('/') || /^[a-zA-Z]:/.test(rel) || rel.split('/').includes('..')) throw new Error('Ese archivo no está dentro de la carpeta abierta como proyecto.');
  const t = String(text || '');
  if (!t.trim()) throw new Error('No hay código para explicar.');
  if (t.length > MAX_SELECTION) throw new Error(`Selecciona un fragmento más corto (máximo ${MAX_SELECTION} caracteres).`);
  return { vacore: 'explain', root: String(root), path: rel, text: t, question: String(question || '').slice(0, 500) };
}

function webviewHtml(port, nonce) {
  const origin = `http://127.0.0.1:${port}`;
  return `<!doctype html><html><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; frame-src ${origin}; style-src 'nonce-${nonce}'; script-src 'nonce-${nonce}';">
<style nonce="${nonce}">html,body,iframe{margin:0;padding:0;width:100%;height:100%;border:0;overflow:hidden;background:#0b1118}</style></head>
<body><iframe id="studio" src="${origin}/" title="VACORE Studio"></iframe>
<script nonce="${nonce}">
const vscode = acquireVsCodeApi(), frame = document.getElementById('studio');
frame.addEventListener('load', () => vscode.postMessage({ type: 'loaded' }));
window.addEventListener('message', e => {            // solo lo que manda la extensión; lo que venga del propio Studio se ignora
  if (e.source === frame.contentWindow || !e.data || e.data.vacore !== 'explain') return;
  frame.contentWindow.postMessage(e.data, '${origin}');
});
</script></body></html>`;
}

module.exports = { extractToken, pythonFor, serverArgs, validPort, projectName, webviewHtml, explainMessage, MAX_SELECTION };
