#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Genera `presupuesto_ec_seed.db`, la base inicial de Presupuesto Ec.

Parte de una base VACÍA con el esquema actual (`init_db`) y fija el perfil de
Ecuador. Sin proyectos, insumos ni biblioteca de ejemplo de otros países.

    python3 scripts/crear_seed_ecuador.py
"""
import os
import sys
import tempfile

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path.insert(0, RAIZ)

import core.config as cfg                                           # noqa: E402
import core.database as d                                           # noqa: E402

DESTINO = os.path.join(RAIZ, 'presupuesto_ec_seed.db')

PERFIL = {'pais': 'EC', 'moneda_defecto': 'Dólares', 'etiqueta_id_tributaria': 'RUC',
          'impuesto_nombre': 'IVA', 'impuesto_pct': '15',
          'rep_empresa_nombre': 'Presupuesto Ec'}


def main():
    fd, tmp = tempfile.mkstemp(suffix='.db')
    os.close(fd)
    os.remove(tmp)
    d.DB_PATH = tmp
    cfg.DB_PATH = tmp
    d.init_db()
    for k, v in PERFIL.items():
        d.set_config(k, v)
    conn = d.get_db()
    conn.execute('VACUUM')
    conn.close()
    os.replace(tmp, DESTINO)
    print('escrito', DESTINO, os.path.getsize(DESTINO), 'bytes')


if __name__ == '__main__':
    main()
