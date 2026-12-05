# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Presupuesto Ec (derivado de IngePresupuestos, Marco Sumari)
"""APU de Ecuador: modo de rendimiento (unidades/día u horas/unidad). Sin Qt.

Esperados a mano. Peón con S=482: costo mensual 681,1303 → jornal 22,7043,
hora 2,8380 (÷240). Rendimiento 10 u/día con cuadrilla 2 → 0,2 jor = 4,54;
en horas: 8/10 = 0,8 h/u × 2 = 1,6 hh × 2,8380 = 4,54.
"""
import os
import shutil
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import core.config as cfg                                           # noqa: E402
import core.database as d                                           # noqa: E402
from core import cuadrillas as CQ                                   # noqa: E402
from core import partidas_ops as ops                                # noqa: E402

SEED_EC = os.path.join(os.path.dirname(__file__), '..', 'presupuesto_ec_seed.db')


@pytest.fixture()
def bd(tmp_path):
    copia = tmp_path / 'ec.db'
    shutil.copy(SEED_EC, copia)
    ant = (d.DB_PATH, cfg.DB_PATH)
    d.DB_PATH = cfg.DB_PATH = str(copia)
    d.init_db()
    c = d.get_db()
    pid = c.execute("INSERT INTO proyectos (nombre, fecha_inicio) "
                    "VALUES ('Obra EC', '2026-06-01')").lastrowid
    c.commit()
    yield c, pid
    c.close()
    d.DB_PATH, cfg.DB_PATH = ant


def _partida(c, pid, rend):
    return c.execute("INSERT INTO partidas (proyecto_id, item, descripcion, unidad, "
                     "metrado, rendimiento) VALUES (?, '01', 'Excavación', 'm3', 10, ?)",
                     (pid, rend)).lastrowid


def _peon(c, pid):
    cid = CQ.crear_categoria(c, pid, 'Peón', 482.0)
    return c.execute("SELECT recurso_id FROM mo_categorias WHERE id=?", (cid,)).fetchone()[0]


def test_cantidad_derivada_formulas():
    f = d.cantidad_derivada
    assert f('MO', 'jor', 2, 10, 8, 'dia') == pytest.approx(0.2)
    assert f('MO', 'hh', 2, 10, 8, 'dia') == pytest.approx(1.6)
    assert f('MO', 'hh', 2, 0.8, 8, 'hora') == pytest.approx(1.6)
    assert f('MO', 'jor', 2, 0.8, 8, 'hora') == pytest.approx(0.2)
    assert f('EQ', 'hm', 1, 0.5, 8, 'hora') == pytest.approx(0.5)
    assert f('MAT', 'kg', 2, 10, 8, 'dia') is None


def test_modo_dia_deriva_como_siempre(bd):
    c, pid = bd
    rid = _peon(c, pid)
    pa = _partida(c, pid, 10)
    ops.insertar_insumo(c, pa, rid, cuadrilla=2)
    d._recalcular_pu(c, pa)
    cant = c.execute("SELECT cantidad FROM acu_items WHERE partida_id=?", (pa,)).fetchone()[0]
    assert cant == pytest.approx(0.2)
    assert c.execute("SELECT precio_unitario FROM partidas WHERE id=?",
                     (pa,)).fetchone()[0] == pytest.approx(4.54, abs=0.01)


def test_modo_hora_deriva_horas_por_unidad(bd):
    c, pid = bd
    rid = _peon(c, pid)
    CQ.fijar_modo_rendimiento(c, pid, 'hora')
    pa = _partida(c, pid, 0.8)
    ops.insertar_insumo(c, pa, rid, cuadrilla=2)
    d._recalcular_pu(c, pa)
    cant = c.execute("SELECT cantidad FROM acu_items WHERE partida_id=?", (pa,)).fetchone()[0]
    assert cant == pytest.approx(1.6)                       # 2 × 0,8 hh
    assert c.execute("SELECT precio_unitario FROM partidas WHERE id=?",
                     (pa,)).fetchone()[0] == pytest.approx(4.54, abs=0.01)


def test_cambiar_de_modo_conserva_el_costo_y_convierte_el_rendimiento(bd):
    c, pid = bd
    rid = _peon(c, pid)
    pa = _partida(c, pid, 10)
    ops.insertar_insumo(c, pa, rid, cuadrilla=2)
    d._recalcular_pu(c, pa)
    pu0 = c.execute("SELECT precio_unitario FROM partidas WHERE id=?", (pa,)).fetchone()[0]
    CQ.fijar_modo_rendimiento(c, pid, 'hora')
    row = c.execute("SELECT rendimiento, precio_unitario FROM partidas WHERE id=?",
                    (pa,)).fetchone()
    assert row['rendimiento'] == pytest.approx(0.8)          # 8 / 10
    assert row['precio_unitario'] == pytest.approx(pu0, abs=0.01)
    CQ.fijar_modo_rendimiento(c, pid, 'dia')
    row = c.execute("SELECT rendimiento, precio_unitario FROM partidas WHERE id=?",
                    (pa,)).fetchone()
    assert row['rendimiento'] == pytest.approx(10)
    assert row['precio_unitario'] == pytest.approx(pu0, abs=0.01)


def test_cambiar_el_rendimiento_en_modo_hora_rederiva(bd):
    c, pid = bd
    rid = _peon(c, pid)
    CQ.fijar_modo_rendimiento(c, pid, 'hora')
    pa = _partida(c, pid, 0.8)
    ops.insertar_insumo(c, pa, rid, cuadrilla=2)
    ops.aplicar_rendimiento(c, pa, 0.5)
    assert c.execute("SELECT cantidad FROM acu_items WHERE partida_id=?",
                     (pa,)).fetchone()[0] == pytest.approx(1.0)


def test_apu_referencial_muestra_indirectos_y_utilidad_sin_cambiar_el_precio(bd):
    from core import pie
    c, pid = bd
    c.execute("UPDATE proyectos SET gf_pct=10, utilidad_pct=5 WHERE id=?", (pid,))
    c.commit()
    ref = pie.apu_referencial(c, pid, 100.0)
    assert [(l['codigo'], l['pct'], l['valor']) for l in ref['lineas']] == \
        [('GG', 10, 10.0), ('UTIL', 5, 5.0)]
    assert ref['total'] == pytest.approx(115.0)          # 100 + 10 + 5
    # el precio de la partida no se toca
    rid = _peon(c, pid)
    pa = _partida(c, pid, 10)
    ops.insertar_insumo(c, pa, rid, cuadrilla=2)
    d._recalcular_pu(c, pa)
    antes = c.execute("SELECT precio_unitario FROM partidas WHERE id=?", (pa,)).fetchone()[0]
    pie.apu_referencial(c, pid, antes)
    assert c.execute("SELECT precio_unitario FROM partidas WHERE id=?",
                     (pa,)).fetchone()[0] == antes


def test_apu_referencial_con_pie_configurado_solo_toma_los_porcentajes_del_cd(bd):
    from core import pie
    c, pid = bd
    c.execute("DELETE FROM pie_rubros WHERE proyecto_id=?", (pid,))
    c.executemany(
        "INSERT INTO pie_rubros (proyecto_id, orden, tipo, codigo, nombre, pct, activo, "
        "mostrar_pct) VALUES (?,?,?,?,?,?,1,1)",
        [(pid, 1, 'pct_cd', 'GG', 'Costos Indirectos', 12.0),
         (pid, 2, 'pct_cd', 'UTIL', 'Utilidad', 8.0),
         (pid, 3, 'subtotal', 'SUB', 'Subtotal', 0),
         (pid, 4, 'pct_sub', 'IGV', 'IVA', 15.0)])
    c.commit()
    ref = pie.apu_referencial(c, pid, 200.0)
    assert [(l['codigo'], l['valor']) for l in ref['lineas']] == [('GG', 24.0), ('UTIL', 16.0)]
    assert ref['total'] == pytest.approx(240.0)          # el IVA no entra
