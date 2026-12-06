#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Presupuesto Ec (derivado de IngePresupuestos, Marco Sumari)
"""Comprueba que un .app de macOS no exija una versión más nueva que la prometida.

Recorre todos los binarios Mach-O del bundle, lee con `otool -l` la versión
mínima de macOS que declaran (LC_BUILD_VERSION → minos, o LC_VERSION_MIN_MACOSX
→ version) y falla si alguno pide más que el máximo permitido. También revisa
`LSMinimumSystemVersion` del Info.plist.

    python scripts/verificar_macos_minimo.py dist/ingepresupuestos.app 12.0

Códigos de salida: 0 todo bien · 1 hay binarios o plist por encima · 2 uso.
Pensado para CI en macOS; la lógica de lectura (`minimo_de_otool`) es pura y se
prueba sin Mac.
"""
from __future__ import annotations

import plistlib
import re
import subprocess
import sys
from pathlib import Path

_MAGIC = {b'\xfe\xed\xfa\xce', b'\xce\xfa\xed\xfe', b'\xfe\xed\xfa\xcf',
          b'\xcf\xfa\xed\xfe', b'\xca\xfe\xba\xbe', b'\xbe\xba\xfe\xca'}


def a_tupla(v: str) -> tuple[int, ...]:
    """'12.0' → (12, 0); '10.13.4' → (10, 13, 4)."""
    return tuple(int(x) for x in v.strip().split('.') if x.isdigit())


def minimo_de_otool(salida: str) -> list[tuple[int, ...]]:
    """Versiones mínimas de macOS que declara un binario (una por arquitectura
    si es universal) a partir de la salida de `otool -l`."""
    out: list[tuple[int, ...]] = []
    # LC_BUILD_VERSION: «platform 1 (macos)… minos 11.0»; otras plataformas
    # (iOS…) no interesan.
    for bloque in re.split(r'(?=^Load command)', salida, flags=re.M):
        if 'LC_BUILD_VERSION' in bloque:
            plat = re.search(r'platform\s+(\S+)', bloque)
            if plat and plat.group(1) not in ('1', 'macos', 'MACOS'):
                continue
            m = re.search(r'minos\s+([\d.]+)', bloque)
            if m:
                out.append(a_tupla(m.group(1)))
        elif 'LC_VERSION_MIN_MACOSX' in bloque:
            m = re.search(r'version\s+([\d.]+)', bloque)
            if m:
                out.append(a_tupla(m.group(1)))
    return out


def es_macho(ruta: Path) -> bool:
    try:
        with open(ruta, 'rb') as f:
            return f.read(4) in _MAGIC
    except OSError:
        return False


def revisar(app: Path, maximo: tuple[int, ...]) -> list[str]:
    """Lista de problemas (vacía = todo bien)."""
    problemas: list[str] = []
    plist = app / 'Contents' / 'Info.plist'
    if plist.is_file():
        info = plistlib.loads(plist.read_bytes())
        ls = info.get('LSMinimumSystemVersion')
        if not ls:
            problemas.append('Info.plist no declara LSMinimumSystemVersion')
        elif a_tupla(ls) > maximo:
            problemas.append(f'Info.plist: LSMinimumSystemVersion {ls} > '
                             f'{".".join(map(str, maximo))}')
    else:
        problemas.append('no se encuentra Contents/Info.plist')
    for ruta in sorted(p for p in app.rglob('*') if p.is_file() and not p.is_symlink()):
        if not es_macho(ruta):
            continue
        r = subprocess.run(['otool', '-l', str(ruta)], capture_output=True,
                           text=True, errors='replace')
        for v in minimo_de_otool(r.stdout):
            if v > maximo:
                problemas.append(f'{ruta.relative_to(app)}: pide macOS '
                                 f'{".".join(map(str, v))}')
                break
    return problemas


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__)
        return 2
    app, maximo = Path(argv[1]), a_tupla(argv[2])
    if not app.is_dir():
        print(f'No existe {app}')
        return 2
    problemas = revisar(app, maximo)
    if problemas:
        print(f'{len(problemas)} problema(s): el .app exige más que macOS {argv[2]}')
        for p in problemas:
            print('  •', p)
        return 1
    print(f'OK: ningún binario de {app.name} exige más que macOS {argv[2]}')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
