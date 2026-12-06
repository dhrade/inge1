# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Presupuesto Ec (derivado de IngePresupuestos, Marco Sumari)
"""Lectura de la versión mínima de macOS (sin Mac: texto de otool de ejemplo)."""
import os
import plistlib
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'scripts'))

import verificar_macos_minimo as V                                  # noqa: E402

BUILD = """Load command 9
      cmd LC_BUILD_VERSION
  cmdsize 32
 platform 1
    minos {minos}
      sdk 15.0
"""
LEGACY = """Load command 8
      cmd LC_VERSION_MIN_MACOSX
  cmdsize 16
  version 10.13
      sdk 10.13
"""


def test_lee_build_version_y_legacy():
    assert V.minimo_de_otool(BUILD.format(minos='12.0')) == [(12, 0)]
    assert V.minimo_de_otool(LEGACY) == [(10, 13)]


def test_binario_universal_da_una_version_por_arquitectura():
    txt = BUILD.format(minos='11.0') + BUILD.format(minos='14.0')
    assert V.minimo_de_otool(txt) == [(11, 0), (14, 0)]


def test_ignora_otras_plataformas():
    ios = BUILD.format(minos='17.0').replace('platform 1', 'platform 2')
    assert V.minimo_de_otool(ios) == []


def test_comparacion_de_versiones():
    assert V.a_tupla('12.0') == (12, 0)
    assert V.a_tupla('14.0') > V.a_tupla('12.0')
    assert V.a_tupla('10.13.4') < V.a_tupla('12.0')


def test_plist_sin_minimo_o_demasiado_alto_es_problema(tmp_path):
    app = tmp_path / 'X.app'
    (app / 'Contents').mkdir(parents=True)
    pl = app / 'Contents' / 'Info.plist'
    pl.write_bytes(plistlib.dumps({'CFBundleName': 'X'}))
    assert any('no declara' in p for p in V.revisar(app, (12, 0)))
    pl.write_bytes(plistlib.dumps({'LSMinimumSystemVersion': '14.0'}))
    assert any('14.0' in p for p in V.revisar(app, (12, 0)))
    pl.write_bytes(plistlib.dumps({'LSMinimumSystemVersion': '12.0'}))
    assert V.revisar(app, (12, 0)) == []
