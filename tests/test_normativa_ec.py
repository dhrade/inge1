# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Presupuesto Ec (derivado de IngePresupuestos, Marco Sumari)
"""Parámetros normativos de Ecuador (Etapa 2). Sin Qt.

Los esperados están calculados A MANO con SBU 482, no con el código bajo prueba.
"""
import os
import shutil
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import core.config as cfg                                           # noqa: E402
import core.database as d                                           # noqa: E402
from core import normativa_ec as N                                  # noqa: E402

SEED_EC = os.path.join(os.path.dirname(__file__), '..', 'presupuesto_ec_seed.db')


@pytest.fixture()
def conn(tmp_path):
    copia = tmp_path / 'ec.db'
    shutil.copy(SEED_EC, copia)
    ant = (d.DB_PATH, cfg.DB_PATH)
    d.DB_PATH = cfg.DB_PATH = str(copia)
    d.init_db()
    c = d.get_db()
    yield c
    c.close()
    d.DB_PATH, cfg.DB_PATH = ant


def test_sbu_por_fecha_de_vigencia(conn):
    assert N.valor(conn, 'sbu', '2026-06-15') == 482.0
    assert N.valor(conn, 'sbu', '2026-12-31') == 482.0
    assert N.valor(conn, 'sbu', '2027-01-01') == 500.0
    assert N.valor(conn, 'sbu', '2025-01-01') == 482.0     # antes del primero: el más antiguo


def test_el_sbu_2027_viene_marcado_a_confirmar(conn):
    h = {r['vigente_desde']: r for r in N.historial(conn, 'sbu')}
    assert h['2026-01-01']['estado'] == N.OFICIAL
    assert 'MDT-2025-195' in h['2026-01-01']['fuente']
    assert h['2027-01-01']['estado'] == N.A_CONFIRMAR


def test_sembrar_no_pisa_lo_que_fijo_el_usuario(conn):
    N.fijar(conn, 'sbu', 510.0, '2027-01-01', fuente='Acuerdo nuevo')
    N.sembrar_defecto(conn)
    assert N.valor(conn, 'sbu', '2027-03-01') == 510.0
    assert N.historial(conn, 'sbu')[0]['estado'] == N.USUARIO


def test_cargas_sociales_con_sbu_482(conn):
    # Salario 482 (un SBU), fecha 2026. Todo a mano:
    #   décimo 3.º 482/12 = 40.1667 · décimo 4.º 482/12 = 40.1667
    #   IESS 11,15 % = 53.7430 · fondos 8,33 % = 40.1506
    #   vacaciones 15/360 = 20.0833 · SECAP 0,5 % = 2.41 · IECE 0,5 % = 2.41
    r = N.cargas_sociales(conn, 482.0, '2026-06-01')
    esperado = {'Décimo tercero': 40.1667, 'Décimo cuarto': 40.1667,
                'Aporte patronal IESS': 53.7430, 'Fondos de reserva': 40.1506,
                'Vacaciones': 20.0833, 'SECAP': 2.41, 'IECE': 2.41}
    got = {n: u for n, u, _ in r['conceptos']}
    assert set(got) == set(esperado)
    for k, v in esperado.items():
        assert got[k] == pytest.approx(v, abs=1e-3), k
    assert r['total_usd'] == pytest.approx(199.1303, abs=2e-3)
    assert r['costo_mensual'] == pytest.approx(681.1303, abs=2e-3)


def test_el_decimo_cuarto_es_monto_fijo_no_porcentaje(conn):
    pct = lambda S: dict((n, p) for n, _, p in N.cargas_sociales(conn, S, '2026-06-01')['conceptos'])
    assert pct(482.0)['Décimo cuarto'] == pytest.approx(8.3333, abs=1e-3)
    assert pct(964.0)['Décimo cuarto'] == pytest.approx(4.1667, abs=1e-3)


def test_cambiar_el_sbu_recalcula_salarios_dependientes(conn):
    assert N.salario_categoria(conn, factor_sbu=1.05, fecha='2026-06-01') == pytest.approx(506.1)
    assert N.salario_categoria(conn, factor_sbu=1.05, fecha='2027-06-01') == pytest.approx(525.0)
    # un salario fijo no depende del SBU
    assert N.salario_categoria(conn, fijo=600.0, fecha='2027-06-01') == 600.0
    # y si el usuario corrige el SBU, todo sigue
    N.fijar(conn, 'sbu', 520.0, '2027-01-01')
    assert N.salario_categoria(conn, factor_sbu=1.0, fecha='2027-06-01') == 520.0


def test_valor_del_proyecto_manda_sobre_el_global(conn):
    pid = conn.execute("INSERT INTO proyectos (nombre) VALUES ('p')").lastrowid
    assert N.valor(conn, 'iva', None, pid) == 15.0
    N.fijar_en_proyecto(conn, pid, 'iva', 5.0)
    assert N.valor(conn, 'iva', None, pid) == 5.0
    assert conn.execute("SELECT igv_pct FROM proyectos WHERE id=?", (pid,)).fetchone()[0] == 5.0
    assert N.valor(conn, 'iva') == 15.0                    # el global no cambió
    N.fijar_en_proyecto(conn, pid, 'iva', 0.0)
    assert N.valor(conn, 'iva', None, pid) == 0.0
    N.fijar_en_proyecto(conn, pid, 'iva', None)
    assert N.valor(conn, 'iva', None, pid) == 15.0


def test_costo_por_hora(conn):
    # (482 + 199.1303) / 240 = 2.83805
    r = N.costo_hora(conn, 482.0, '2026-06-01')
    assert r['horas_mes'] == 240.0
    assert r['costo_hora'] == pytest.approx(2.83805, abs=1e-3)


def test_se_puede_apagar_cada_carga(conn):
    r = N.cargas_sociales(conn, 482.0, '2026-06-01', fondos_reserva=False,
                          vacaciones=False, secap_iece=False)
    assert [n for n, _, _ in r['conceptos']] == ['Décimo tercero', 'Décimo cuarto',
                                                  'Aporte patronal IESS']


def test_validaciones(conn):
    with pytest.raises(ValueError):
        N.fijar(conn, 'sbu', -1)
    with pytest.raises(KeyError):
        N.valor(conn, 'no_existe')
    with pytest.raises(ValueError):
        N.cargas_sociales(conn, 0)


def test_resumen_para_el_panel(conn):
    filas = {f['clave']: f for f in N.resumen(conn, '2026-06-01')}
    assert set(filas) == set(N.CLAVES)
    assert filas['sbu']['valor'] == 482.0 and filas['sbu']['estado'] == N.OFICIAL
    assert filas['secap']['estado'] == N.A_CONFIRMAR
