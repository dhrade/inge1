# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Presupuesto Ec (derivado de IngePresupuestos, Marco Sumari)
"""Cargas sociales de Ecuador en categorías y cuadrillas (Etapa 3). Sin Qt.

Esperados a mano. Con salario S (USD/mes), costo mensual = S·1,3298 + SBU/12
(1,3298 = 1 + 8,3333 % + 11,15 % + 8,33 % + 4,1667 % + 1 %; SBU/12 = décimo 4.º).
SBU 482 → S=482: 681,1303 · S=600: 838,0467. Jornal = costo·8/240; hora = costo/240.
"""
import os
import shutil
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import core.config as cfg                                           # noqa: E402
import core.database as d                                           # noqa: E402
from core import cuadrillas as CQ                                   # noqa: E402
from core import fsr as F                                           # noqa: E402
from core import normativa_ec as N                                  # noqa: E402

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


def _recurso(c, rid):
    return c.execute("SELECT unidad, precio, tipo FROM recursos WHERE id=?", (rid,)).fetchone()


def test_el_catalogo_de_salarios_viene_vacio(bd):
    c, _ = bd
    assert c.execute("SELECT COUNT(*) FROM normativa_salarios").fetchone()[0] == 0
    assert N.salarios_vigentes(c) == []


def test_proyecto_en_ecuador_usa_el_metodo_ec_por_defecto(bd):
    c, pid = bd
    p = CQ.parametros(c, pid)
    assert p.metodo == F.METODO_EC
    assert (p.ec_sbu, p.ec_horas_mes, p.ec_horas_unidad) == (482.0, 240.0, 8.0)


def test_categoria_en_modo_dia_es_un_jornal(bd):
    c, pid = bd
    cid = CQ.crear_categoria(c, pid, 'Peón', 482.0)
    cat = c.execute("SELECT * FROM mo_categorias WHERE id=?", (cid,)).fetchone()
    assert cat['fsr'] == pytest.approx(1.41313, abs=1e-5)
    r = _recurso(c, cat['recurso_id'])
    assert (r['unidad'], r['tipo']) == ('jor', 'MO')
    assert r['precio'] == pytest.approx(22.7043, abs=1e-3)       # 681,1303 · 8 / 240


def test_modo_hora_cambia_la_unidad_y_el_precio(bd):
    c, pid = bd
    cid = CQ.crear_categoria(c, pid, 'Peón', 482.0)
    CQ.fijar_modo_rendimiento(c, pid, 'hora')
    rid = c.execute("SELECT recurso_id FROM mo_categorias WHERE id=?", (cid,)).fetchone()[0]
    r = _recurso(c, rid)
    assert (r['unidad'], round(r['precio'], 3)) == ('hh', 2.838)  # 681,1303 / 240
    CQ.fijar_modo_rendimiento(c, pid, 'dia')
    assert _recurso(c, rid)['unidad'] == 'jor'
    with pytest.raises(ValueError):
        CQ.fijar_modo_rendimiento(c, pid, 'semana')


def test_cuadrilla_suma_los_costos_reales(bd):
    c, pid = bd
    a = CQ.crear_categoria(c, pid, 'Peón', 482.0)
    b = CQ.crear_categoria(c, pid, 'Albañil', 600.0)
    q = CQ.crear_cuadrilla(c, pid, 'Cuadrilla 1', [(a, 1), (b, 2)])
    # 22,70434 + 2 · 27,93489 = 78,57412 por jornal
    costo = c.execute("SELECT costo FROM cuadrillas WHERE id=?", (q,)).fetchone()[0]
    assert costo == pytest.approx(78.5741, abs=1e-3)
    CQ.fijar_modo_rendimiento(c, pid, 'hora')                  # por hora: ÷ 8
    assert c.execute("SELECT costo FROM cuadrillas WHERE id=?", (q,)).fetchone()[0] \
        == pytest.approx(78.5741 / 8, abs=1e-3)


def test_apagar_cargas_por_proyecto(bd):
    c, pid = bd
    cid = CQ.crear_categoria(c, pid, 'Peón', 482.0)
    p = CQ.parametros(c, pid)
    p.ec_fondos_reserva = p.ec_vacaciones = p.ec_secap_iece = 0
    CQ.guardar_parametros(c, pid, p)
    # 482 + 40,1667 + 40,1667 + 53,7430 = 616,0764 → jornal 20,5359
    pr = c.execute("SELECT r.precio FROM mo_categorias m JOIN recursos r ON r.id=m.recurso_id "
                   "WHERE m.id=?", (cid,)).fetchone()[0]
    assert pr == pytest.approx(20.5359, abs=1e-3)


def test_categoria_con_factor_sigue_al_sbu(bd):
    c, pid = bd
    csv = ("codigo,nombre,estructura,factor_sbu,salario_fijo,vigente_desde,fuente\n"
           "T1,Categoría de prueba,Prueba,1.05,,2026-01-01,datos de prueba\n")
    assert N.importar_salarios_csv(c, csv) == 1
    cid = CQ.crear_categoria_desde_catalogo(c, pid, 'T1')
    sal = lambda: c.execute("SELECT salario_nominal FROM mo_categorias WHERE id=?",
                            (cid,)).fetchone()[0]
    assert sal() == pytest.approx(506.1)                       # 482 · 1,05
    # el proyecto empieza en 2027: rige el SBU de 500
    c.execute("UPDATE proyectos SET fecha_inicio='2027-02-01' WHERE id=?", (pid,))
    CQ.recalcular(c, pid)
    assert sal() == pytest.approx(525.0)                       # 500 · 1,05
    # y si el usuario corrige el SBU de 2027
    N.fijar(c, 'sbu', 520.0, '2027-01-01')
    CQ.recalcular(c, pid)
    assert sal() == pytest.approx(546.0)                       # 520 · 1,05


def test_la_categoria_manual_en_ec_pasa_de_mensual_a_la_unidad(bd):
    c, pid = bd
    cid = CQ.crear_categoria(c, pid, 'Manual', 600.0, fsr_manual=1.5)
    rid = c.execute("SELECT recurso_id FROM mo_categorias WHERE id=?", (cid,)).fetchone()[0]
    assert _recurso(c, rid)['precio'] == pytest.approx(600 * 1.5 * 8 / 240)   # 30


def test_importar_salarios_valida_todo_o_nada(bd):
    c, _ = bd
    encabezado = "codigo,nombre,estructura,factor_sbu,salario_fijo,vigente_desde,fuente\n"
    malos = [
        encabezado + "A,Uno,,1.1,,2026-01-01,x\nB,Dos,,,,2026-01-01,x\n",        # sin monto
        encabezado + "A,Uno,,1.1,,enero,x\n",                                    # fecha mala
        encabezado + "A,Uno,,-2,,2026-01-01,x\n",                                # negativo
        "codigo,nombre\nA,Uno\n",                                                # faltan columnas
        "",
    ]
    for m in malos:
        with pytest.raises(ValueError):
            N.importar_salarios_csv(c, m)
    assert c.execute("SELECT COUNT(*) FROM normativa_salarios").fetchone()[0] == 0
    ok = "codigo;nombre;estructura;factor_sbu;salario_fijo;vigente_desde;fuente\nA;Uno;;1,1;;2026-01-01;x\n"
    assert N.importar_salarios_csv(c, ok) == 1                                    # ; y coma decimal


def test_migrar_es_idempotente(bd):
    c, _ = bd
    CQ.migrar(c)
    CQ.migrar(c)
    cols = {r[1] for r in c.execute("PRAGMA table_info(mo_categorias)")}
    assert {'factor_sbu', 'catalogo_codigo'} <= cols
