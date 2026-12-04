# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Presupuesto Ec (derivado de IngePresupuestos, Marco Sumari)
"""Perfil de Ecuador (Etapa 1): país por defecto, USD, IVA 15 %, pie ecuatoriano
y base inicial limpia. No usa Qt: corre con `pytest tests/test_perfil_ecuador.py`.
"""
import os
import shutil
import sqlite3
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import core.config as cfg                                           # noqa: E402
import core.database as d                                           # noqa: E402

RAIZ = os.path.join(os.path.dirname(__file__), '..')
SEED_EC = os.path.join(RAIZ, 'presupuesto_ec_seed.db')

import pytest                                                       # noqa: E402

from core import paises                                             # noqa: E402
from core.pie import calcular_pie, lineas_por_defecto               # noqa: E402


@pytest.fixture(autouse=True)
def _base_ecuador(tmp_path):
    """Copia de la base inicial para CADA test: otros módulos fijan `DB_PATH` al
    importarse y, sin esto, este test leería la base de otro."""
    copia = tmp_path / 'ec.db'
    shutil.copy(SEED_EC, copia)
    ant = (d.DB_PATH, cfg.DB_PATH)
    d.DB_PATH = cfg.DB_PATH = str(copia)
    d.init_db()
    yield
    d.DB_PATH, cfg.DB_PATH = ant


def test_la_base_inicial_viene_para_ecuador_y_sin_datos_de_peru():
    assert paises.pais_actual() == 'EC'
    assert d.get_config('moneda_defecto') == 'Dólares'
    assert paises.impuesto() == ('IVA', 15.0)
    s = sqlite3.connect(SEED_EC)
    try:
        for tabla in ('proyectos', 'partidas', 'recursos', 'biblioteca_cu'):
            assert s.execute(f'SELECT COUNT(*) FROM {tabla}').fetchone()[0] == 0, tabla
    finally:
        s.close()


def test_el_perfil_de_ecuador():
    p = paises.PAISES['EC']
    assert (p['moneda'], p['id'], p['imp']) == ('Dólares', 'RUC', ('IVA', 15.0))
    assert p['moneda'] in cfg.MONEDAS
    assert paises.PAIS_DEFECTO == 'EC'


def test_proyecto_nuevo_nace_en_dolares_con_iva_15():
    conn = d.get_db()
    try:
        pid = conn.execute("INSERT INTO proyectos (nombre) VALUES ('EC')").lastrowid
        fila = conn.execute("SELECT moneda, igv_pct FROM proyectos WHERE id=?", (pid,)).fetchone()
        assert (fila['moneda'], fila['igv_pct']) == ('Dólares', 15.0)
    finally:
        conn.rollback()
        conn.close()


def test_pie_ecuatoriano_indirectos_utilidad_subtotal_e_iva():
    proy = {'igv_pct': 15.0, 'gf_pct': 10.0, 'utilidad_pct': 5.0}
    lineas = lineas_por_defecto(proy)
    assert [x[1] for x in lineas] == ['Costos Indirectos', 'Imprevistos', 'Utilidad',
                                      'Subtotal', 'IVA (15%)']
    assert [x[0] for x in lineas][-1] == 'IGV'        # el código interno no cambia
    conn = d.get_db()
    try:
        pid = conn.execute("INSERT INTO proyectos (nombre) VALUES ('pie EC')").lastrowid
        for x in lineas:
            conn.execute("INSERT INTO pie_rubros (proyecto_id,codigo,nombre,pct,activo,"
                         "orden,tipo,mostrar_pct) VALUES (?,?,?,?,?,?,?,?)", (pid, *x))
        # CD 1000: +10 % indirectos +5 % utilidad = 1150; IVA 15 % = 172.50; total 1322.50
        vistas, total = calcular_pie(conn, pid, 1000.0)
        assert total == 1322.50
        iva = [l for l in vistas if l['codigo'] == 'IGV'][0]
        assert iva['valor'] == 172.50
        # IVA configurable: 5 % y 0 %
        for tasa, esperado in ((5.0, 1207.50), (0.0, 1150.0)):
            conn.execute("UPDATE pie_rubros SET pct=? WHERE proyecto_id=? AND codigo='IGV'",
                         (tasa, pid))
            assert calcular_pie(conn, pid, 1000.0)[1] == esperado
    finally:
        conn.rollback()
        conn.close()
