# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Presupuesto Ec (derivado de IngePresupuestos, Marco Sumari)
"""Insumos con vigencia, fuente y nota del precio. Sin Qt."""
import os
import shutil
import sys
from datetime import date

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import core.config as cfg                                           # noqa: E402
import core.database as d                                           # noqa: E402
from core import catalogos_json as CJ                               # noqa: E402
from core import importar_excel_insumos as IX                       # noqa: E402

SEED_EC = os.path.join(os.path.dirname(__file__), '..', 'presupuesto_ec_seed.db')


@pytest.fixture()
def bd(tmp_path):
    copia = tmp_path / 'ec.db'
    shutil.copy(SEED_EC, copia)
    ant = (d.DB_PATH, cfg.DB_PATH)
    d.DB_PATH = cfg.DB_PATH = str(copia)
    d.init_db()
    yield
    d.DB_PATH, cfg.DB_PATH = ant


def _fila(cod):
    c = d.get_db()
    try:
        return dict(c.execute("SELECT * FROM recursos WHERE codigo=?", (cod,)).fetchone())
    finally:
        c.close()


def test_la_tabla_tiene_las_columnas(bd):
    c = d.get_db()
    cols = {r[1] for r in c.execute("PRAGMA table_info(recursos)")}
    c.close()
    assert {'fecha_precio', 'fuente_precio', 'nota'} <= cols


def test_json_conserva_vigencia_fuente_y_nota(bd, tmp_path):
    c = d.get_db()
    c.execute("INSERT INTO recursos (codigo, descripcion, tipo, unidad, precio, "
              "fecha_precio, fuente_precio, nota) VALUES "
              "('C-1','Cemento 50 kg','MAT','saco',8.5,'2026-11-30','Proforma 123','Sin transporte')")
    c.commit()
    c.close()
    ruta = str(tmp_path / 'ins.json')
    assert CJ.exportar_recursos_json(ruta) == 1
    assert 'Proforma 123' in open(ruta, encoding='utf-8').read()
    c = d.get_db()
    c.execute("DELETE FROM recursos")
    c.commit()
    c.close()
    assert CJ.importar_recursos_json(ruta)['ok']
    f = _fila('C-1')
    assert (f['fecha_precio'], f['fuente_precio'], f['nota']) == \
        ('2026-11-30', 'Proforma 123', 'Sin transporte')
    assert f['precio'] == 8.5


def test_la_carga_de_excel_fecha_el_precio_solo_si_cambia(bd):
    ins = IX.Insumo(1, 'M-1', 'MAT', 'Arena', 'm3', 20.0, None)
    IX.importar_insumos([ins])
    assert _fila('M-1')['fecha_precio'] == date.today().isoformat()
    c = d.get_db()
    c.execute("UPDATE recursos SET fecha_precio='2026-01-01' WHERE codigo='M-1'")
    c.commit()
    c.close()
    IX.importar_insumos([IX.Insumo(1, 'M-1', 'MAT', 'Arena', 'm3', 20.0, None)])
    assert _fila('M-1')['fecha_precio'] == '2026-01-01'      # mismo precio: no se toca
    IX.importar_insumos([IX.Insumo(1, 'M-1', 'MAT', 'Arena', 'm3', 22.0, None)])
    assert _fila('M-1')['fecha_precio'] == date.today().isoformat()
