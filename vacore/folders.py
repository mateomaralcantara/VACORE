"""Explorador de carpetas para elegir un proyecto sin escribir la ruta. Solo lista NOMBRES de carpetas (nunca archivos ni su contenido)."""
import os, string
from pathlib import Path
from .core import VacoreError, projects_dir
from .inventory import MARKERS

MAX_FOLDERS = 500

def _is_project(p):
    try: return any((p / m).exists() for m in MARKERS)
    except OSError: return False

def _entry(p, name=None): return {'name': name or p.name or str(p), 'path': str(p), 'project': _is_project(p)}

def roots():
    """Puntos de partida: carpeta de proyectos de VACORE, perfil, Escritorio, Documentos y, en Windows, las unidades."""
    home = Path.home(); out = []
    for p in (projects_dir(), home / 'Desktop', home / 'Escritorio', home / 'Documents', home / 'Documentos', home):
        if p.is_dir() and all(str(p) != x['path'] for x in out): out.append(_entry(p, ('Mis proyectos de VACORE' if p == projects_dir() else None)))
    if os.name == 'nt':
        for d in string.ascii_uppercase:
            r = Path(f'{d}:\\')
            if r.exists(): out.append(_entry(r, f'Unidad {d}:'))
    else: out.append(_entry(Path('/'), 'Raíz del sistema'))
    return {'path': '', 'parent': None, 'folders': out, 'is_project': False}

def browse(path):
    if not path: return roots()
    try: p = Path(str(path)).expanduser().resolve(strict=True)
    except (OSError, RuntimeError, ValueError): raise VacoreError('No encuentro esa carpeta.')
    if not p.is_dir(): raise VacoreError('Eso no es una carpeta.')
    folders = []
    try:
        for x in sorted(p.iterdir(), key=lambda q: q.name.lower()):
            if x.name.startswith('.') or x.is_symlink(): continue
            try:
                if x.is_dir(): folders.append(_entry(x))
            except OSError: continue
            if len(folders) >= MAX_FOLDERS: break
    except PermissionError: raise VacoreError('No tengo permiso para ver esa carpeta.')
    parent = str(p.parent) if p.parent != p else ''
    return {'path': str(p), 'parent': parent, 'folders': folders, 'is_project': _is_project(p), 'truncated': len(folders) >= MAX_FOLDERS}
