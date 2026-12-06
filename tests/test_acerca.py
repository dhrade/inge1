# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Marco Sumari
# This file is part of IngePresupuestos — https://ingepresupuestos.com
# Software libre bajo la GNU GPL v3 o posterior. Ver el archivo LICENSE.
"""Acerca de: sin ventana de donaciones (eran del autor original, Perú).

Corre con:  QT_QPA_PLATFORM=offscreen venv/bin/python3 tests/test_acerca.py
"""
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PySide6.QtWidgets import QApplication

import core.database as d

_app = QApplication.instance() or QApplication([])
SEED = os.path.join(os.path.dirname(__file__), '..', 'presupuestos_seed.db')
_fd, _tmpdb = tempfile.mkstemp(suffix='_acerca_test.db')
os.close(_fd)
shutil.copy(SEED, _tmpdb)


def _bd():
    if d.DB_PATH != _tmpdb:
        d.DB_PATH = _tmpdb
        d.init_db()


def test_acerca_de_no_ofrece_donaciones_al_autor_original():
    from views import acerca_view
    assert not hasattr(acerca_view.AcercaView, '_abrir_apoyo')
    assert not hasattr(acerca_view.AcercaView, 'LIBERAPAY_URL')


if __name__ == '__main__':
    import pytest
    sys.exit(pytest.main([__file__, '-q']))
