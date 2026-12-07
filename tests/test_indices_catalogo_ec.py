# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Presupuesto Ec (derivado de IngePresupuestos, Marco Sumari)
"""Catálogo de índices de Ecuador: editable, sin datos ni fuentes externas."""
import os
import shutil
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import core.config as cfg                                           # noqa: E402
import core.database as d                                           # noqa: E402
import core.indices_inei as I                                       # noqa: E402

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


def test_hay_una_sola_serie_y_no_hay_fuentes_externas():
    assert [c for c, _ in I.series_disponibles()] == [I.SERIE_ACTUAL]
    assert I.serie_de(2020, 1) == I.serie_de(2030, 12) == I.SERIE_ACTUAL
    assert I.diccionario_oficial() == {}
    for nombre in ('descargar_desde_url', 'buscar_resoluciones_gobpe',
                   'descargar_ultimo_inei', 'refrescar_valores_oficiales'):
        assert not hasattr(I, nombre)


def test_el_catalogo_arranca_sin_indices_genericos_y_con_un_area(bd):
    I.asegurar_seed()
    cods = {r['codigo']: r['nombre'] for r in I.listar_indices()}
    assert cods == {}
    assert [a['codigo'] for a in I.listar_areas()] == ['01']
    assert I.listar_areas()[0]['nombre'] == 'Nacional'


def test_el_usuario_agrega_y_guarda_valores(bd):
    I.asegurar_seed()
    codigo = '010101001'
    I.crear_indice(codigo, 'Cemento')
    I.guardar_valor(codigo, 2026, 1, 100.0)
    I.guardar_valor(codigo, 2026, 3, 110.0)
    assert codigo in {r['codigo'] for r in I.listar_indices()}
    m = I.obtener_matriz(codigo)
    assert m[2026][1] == 100.0 and m[2026][3] == 110.0


def test_exportar_e_importar_json_conserva_los_valores(bd, tmp_path):
    I.asegurar_seed()
    codigo = '010101001'
    I.crear_indice(codigo, 'Cemento')
    I.guardar_valor(codigo, 2026, 5, 123.4)
    ruta = str(tmp_path / 'indices.json')
    assert I.exportar_json(ruta) == 1
    I.eliminar_valor(codigo, 2026, 5)
    assert I.obtener_matriz(codigo) == {}
    assert I.importar_json(ruta)['ok']
    assert I.obtener_matriz(codigo)[2026][5] == 123.4



def test_admite_codigo_ipco_de_nueve_digitos_y_conserva_el_legado():
    assert I.es_codigo_iu('010101001')
    assert I.codigo_iu('010101001') == '010101001'
    assert I.es_codigo_iu('47-1')
    assert I.codigo_iu('7') == '07'
    assert not I.es_codigo_iu('0101010010')
