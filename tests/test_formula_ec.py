# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Presupuesto Ec (derivado de IngePresupuestos, Marco Sumari)
"""Topes de la fórmula polinómica en Ecuador (parámetros normativos). Sin Qt."""
import os
import shutil
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import core.config as cfg                                           # noqa: E402
import core.database as d                                           # noqa: E402
import core.formula_polinomica as F                                 # noqa: E402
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
    c.close()
    yield pid
    d.DB_PATH, cfg.DB_PATH = ant


def test_limites_por_defecto_en_ecuador(bd):
    lim = F.limites(bd)
    assert lim['max_monomios'] == 10            # Reglamento LOSNCP, art. 270
    assert lim['min_incidencia'] == pytest.approx(0.05)
    assert lim['max_formulas'] == 99
    assert 'LOSNCP' in lim['norma']


def test_el_estado_de_cada_tope_es_visible(bd):
    c = d.get_db()
    filas = {f['clave']: f['estado'] for f in N.resumen(c, '2026-12-05', bd)}
    c.close()
    assert filas['formula_max_componentes'] == N.OFICIAL
    assert filas['formula_min_incidencia'] == N.A_CONFIRMAR


def test_los_topes_se_editan_por_proyecto(bd):
    c = d.get_db()
    N.fijar_en_proyecto(c, bd, 'formula_max_componentes', 6)
    N.fijar_en_proyecto(c, bd, 'formula_min_incidencia', 2.5)
    N.fijar_en_proyecto(c, bd, 'formula_max_formulas', 2)
    c.close()
    lim = F.limites(bd)
    assert lim['max_monomios'] == 6
    assert lim['min_incidencia'] == pytest.approx(0.025)
    assert lim['max_formulas'] == 2


def test_crear_formula_respeta_el_tope_configurado(bd):
    c = d.get_db()
    N.fijar_en_proyecto(c, bd, 'formula_max_formulas', 2)
    c.close()
    F.listar_formulas(bd)                       # crea la primera
    F.crear_formula(bd, 'Segunda')
    with pytest.raises(ValueError, match='hasta 2'):
        F.crear_formula(bd, 'Tercera')


def test_fuera_de_ecuador_se_conservan_las_constantes_peruanas(bd):
    d.set_config('pais', 'MX')
    lim = F.limites(bd)
    assert (lim['max_monomios'], lim['min_incidencia'], lim['max_formulas']) == (8, 0.05, 4)
