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

function webviewHtml(port, nonce) {
  const url = `http://127.0.0.1:${port}/`;
  return `<!doctype html><html><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; frame-src ${url.slice(0, -1)}; style-src 'nonce-${nonce}';">
<style nonce="${nonce}">html,body,iframe{margin:0;padding:0;width:100%;height:100%;border:0;overflow:hidden;background:#0b1118}</style></head>
<body><iframe src="${url}" title="VACORE Studio"></iframe></body></html>`;
}

module.exports = { extractToken, pythonFor, serverArgs, validPort, projectName, webviewHtml };
