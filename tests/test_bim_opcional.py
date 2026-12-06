# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Presupuesto Ec (derivado de IngePresupuestos, Marco Sumari)
"""BIM/IFC es opcional: sin IfcOpenShell todo funciona menos la vista 3D.

Los tests «sin» simulan que el paquete no está (no hace falta desinstalarlo);
los «con» se saltan si no está instalado. Sin Qt.
"""
import importlib.util
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from core import bim_geometria as geo                               # noqa: E402
from core.ifc_importer import parse_ifc                             # noqa: E402

FX = os.path.join(os.path.dirname(__file__), 'fixtures', 'bim')
IFC = os.path.join(FX, 'takeoff-ejemplo.ifc')
HAY_IFCOPENSHELL = importlib.util.find_spec('ifcopenshell') is not None


@pytest.fixture()
def sin_ifcopenshell(monkeypatch):
    real = importlib.util.find_spec

    def falso(nombre, *a, **k):
        return None if nombre.split('.')[0] == 'ifcopenshell' else real(nombre, *a, **k)

    monkeypatch.setattr(importlib.util, 'find_spec', falso)


def test_sin_ifcopenshell_no_esta_disponible(sin_ifcopenshell):
    assert geo.disponible() is False


def test_sin_ifcopenshell_la_vista_3d_explica_que_falta(sin_ifcopenshell, tmp_path, monkeypatch):
    monkeypatch.setattr(geo, 'abrir_cache', lambda ruta: None)
    with pytest.raises(geo.ErrorGeometria, match='Falta IfcOpenShell'):
        geo.convertir(IFC)


def test_sin_ifcopenshell_se_puede_leer_el_ifc_y_sacar_cantidades(sin_ifcopenshell):
    """El metrado desde IFC usa un lector propio en Python puro."""
    r = parse_ifc(IFC)
    assert r, "el IFC de ejemplo debe producir elementos"


def test_los_modulos_bim_se_importan_sin_el_paquete(sin_ifcopenshell):
    import core.bim_modelo        # noqa: F401
    import core.ifc_lector        # noqa: F401
    assert 'ifcopenshell' not in sys.modules or HAY_IFCOPENSHELL


@pytest.mark.skipif(not HAY_IFCOPENSHELL, reason='IfcOpenShell no está instalado')
def test_con_ifcopenshell_esta_disponible():
    assert geo.disponible() is True
