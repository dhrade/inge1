#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Genera la base inicial de Presupuesto Ec con catálogos y APU ecuatorianos.

La semilla se construye desde cero para instalaciones nuevas. No toca bases de
usuarios existentes. Los precios comerciales sin cotización quedan en cero y
marcados explícitamente como pendientes; los salarios mensuales de referencia
se conservan en sus campos propios y NO se convierten en costo-hora sin validar
cargas sociales, jornada y beneficios.
"""
import os
import sys
import tempfile

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path.insert(0, RAIZ)

import core.config as cfg
import core.database as d

DESTINO = os.path.join(RAIZ, 'presupuesto_ec_seed.db')

PERFIL = {
    'pais': 'EC', 'moneda_defecto': 'Dólares',
    'etiqueta_id_tributaria': 'RUC', 'impuesto_nombre': 'IVA',
    'impuesto_pct': '15', 'rep_empresa_nombre': 'Presupuesto Ec'
}

# Valores mensuales tomados de la hoja Salarios de la base ecuatoriana de
# trabajo (corte 03-12-2026; fuente consignada: CAMICON 2026 / Contraloría).
# Se conservan como salario_mensual; no son costo-hora APU ni incluyen aquí
# un cálculo de IESS/beneficios. Deben validarse antes de contratar.
SALARIOS = [
    ('MO-PEON', 'Peón', 494.53),
    ('MO-AY-ALB', 'Ayudante de albañil', 494.53),
    ('MO-AY-CARP', 'Ayudante de carpintero', 494.53),
    ('MO-AY-ELEC', 'Ayudante de electricista', 494.53),
    ('MO-AY-FIER', 'Ayudante de fierrero', 494.53),
    ('MO-AY-PLOM', 'Ayudante de plomero', 494.53),
    ('MO-ALB', 'Albañil', 500.98),
    ('MO-OP-LIV', 'Operador de equipo liviano', 500.98),
    ('MO-FIER', 'Fierrero', 500.98),
    ('MO-CARP', 'Carpintero', 500.98),
    ('MO-MAM', 'Mampostero', 500.98),
    ('MO-ENL', 'Enlucidor', 500.98),
    ('MO-MAESTRO', 'Maestro de obra', 530.14),
    ('MO-TOPO', 'Topógrafo', 558.54),
    ('MO-OP-EXC', 'Operador de excavadora', 558.54),
]
FUENTE_SALARIOS = 'CAMICON 2026 / Contraloría — base de trabajo; validar vigencia y costo-hora'

MATERIALES = [
    ('CEM-GU-50', 'Cemento Portland tipo GU, saco 50 kg', 'saco'),
    ('ARENA-LAV', 'Arena lavada para hormigón', 'm3'),
    ('RIPIO-TRIT', 'Ripio triturado para hormigón', 'm3'),
    ('AGUA', 'Agua para mezclado y mortero', 'm3'),
    ('BLOQ-15', 'Bloque de hormigón de 15 cm', 'u'),
    ('ARENA-MORT', 'Arena para mortero', 'm3'),
    ('ACERO-REF', 'Acero de refuerzo corrugado', 'kg'),
    ('ALAMBRE-REC', 'Alambre recocido', 'kg'),
]
EQUIPOS = [
    ('MEZ-1S', 'Concretera de un saco', 'h'),
    ('CORTADORA-AC', 'Cortadora/dobladora de acero', 'h'),
    ('RETRO', 'Retroexcavadora', 'h'),
    ('EST-TOTAL', 'Estación total y accesorios', 'h'),
]

# Código de componente de la hoja APU_Componentes -> código estable del
# catálogo de mano de obra. CADENERO no tenía salario en la tabla fuente.
ALIAS_MO = {
    'ALBANIL': 'MO-ALB', 'PEON': 'MO-PEON', 'MAMPOSTERO': 'MO-MAM',
    'AY-ALB': 'MO-AY-ALB', 'ENLUCIDOR': 'MO-ENL', 'FIERRERO': 'MO-FIER',
    'AY-FIERRERO': 'MO-AY-FIER', 'OP-RETRO': 'MO-OP-EXC',
    'TOPOGRAFO': 'MO-TOPO', 'CADENERO': 'MO-CADENERO',
}
DESCRIPCIONES_MO_EXTRA = {
    'MO-CADENERO': 'Cadenero (sin salario de referencia cargado)'
}

# Cada APU contiene su rendimiento por jornada de 8 horas y una composición.
# Las cantidades de mano de obra se derivan de la cuadrilla y el rendimiento
# al usar el análisis; por eso se mantienen en cero en la plantilla.
APUS = [
    ('EC-HOR-001', "Hormigón simple f'c=210 kg/cm² preparado en obra", 'm3',
     'Estructuras y hormigones', 8, [
        ('MAT','CEM-GU-50',7,0), ('MAT','ARENA-LAV',0.56,0),
        ('MAT','RIPIO-TRIT',0.84,0), ('MAT','AGUA',0.18,0),
        ('EQ','MEZ-1S',0.4,0), ('MO','ALBANIL',0,1), ('MO','PEON',0,2)]),
    ('EC-MAM-001', 'Mampostería de bloque de hormigón de 15 cm', 'm2',
     'Mampostería', 10, [
        ('MAT','BLOQ-15',12.5,0), ('MAT','CEM-GU-50',0.15,0),
        ('MAT','ARENA-MORT',0.025,0), ('MAT','AGUA',0.008,0),
        ('MO','MAMPOSTERO',0,1), ('MO','AY-ALB',0,1)]),
    ('EC-ENL-001', 'Enlucido vertical con mortero cemento-arena', 'm2',
     'Acabados y enlucidos', 12, [
        ('MAT','CEM-GU-50',0.12,0), ('MAT','ARENA-MORT',0.025,0),
        ('MAT','AGUA',0.008,0), ('MO','ENLUCIDOR',0,1), ('MO','PEON',0,1)]),
    ('EC-ACE-001', 'Acero de refuerzo cortado, doblado y colocado', 'kg',
     'Estructuras y acero', 100, [
        ('MAT','ACERO-REF',1.05,0), ('MAT','ALAMBRE-REC',0.01,0),
        ('EQ','CORTADORA-AC',0.01,0), ('MO','FIERRERO',0,1),
        ('MO','AY-FIERRERO',0,1)]),
    ('EC-EXC-001', 'Excavación manual en suelo común', 'm3',
     'Movimiento de tierras', 2, [('MO','PEON',0,4)]),
    ('EC-EXC-002', 'Excavación con retroexcavadora en suelo común', 'm3',
     'Movimiento de tierras', 20, [
        ('EQ','RETRO',0.05,0), ('MO','OP-RETRO',0,1), ('MO','PEON',0,1)]),
    ('EC-REP-001', 'Replanteo y nivelación topográfica', 'm2',
     'Preliminares y topografía', 500, [
        ('EQ','EST-TOTAL',0.016,0), ('MO','TOPOGRAFO',0,1),
        ('MO','CADENERO',0,1)]),
]

def sembrar_catalogo(conn):
    """Carga recursos independientes y APU de referencia en una BD nueva."""
    recursos = {}

    def recurso(codigo, descripcion, tipo, unidad, fuente, fecha=''):
        cur = conn.execute(
            """INSERT INTO recursos
               (codigo,descripcion,tipo,unidad,precio,indice_inei,proveedor,
                fuente_precio,fecha_precio,nota)
               VALUES (?,?,?,?,0,'','',?,?,?)""",
            (codigo, descripcion, tipo, unidad, fuente, fecha, fuente)
        )
        recursos[(tipo, codigo)] = cur.lastrowid

    for codigo, desc, salario in SALARIOS:
        recurso(codigo, desc, 'MO', 'hh', FUENTE_SALARIOS, '2026-01-01')
        rid = recursos[('MO', codigo)]
        conn.execute(
            """UPDATE catalogo_mano_obra
               SET cargo=?, salario_mensual=?, salario_hora=NULL,
                   cargas_sociales_pct=NULL, especialidad=''
               WHERE recurso_id=?""",
            (desc, salario, rid)
        )
    recurso('MO-CADENERO', DESCRIPCIONES_MO_EXTRA['MO-CADENERO'],
            'MO', 'hh', 'Sin salario de referencia; completar por usuario')
    for codigo, desc, unidad in MATERIALES:
        recurso(codigo, desc, 'MAT', unidad,
                'Base inicial Presupuesto Ec — precio pendiente de cotización')
    for codigo, desc, unidad in EQUIPOS:
        recurso(codigo, desc, 'EQ', unidad,
                'Base inicial Presupuesto Ec — tarifa pendiente de cotización')

    for codigo, descripcion, unidad, grupo, rendimiento, componentes in APUS:
        cur = conn.execute(
            """INSERT INTO biblioteca_cu
               (descripcion,unidad,rendimiento,costo_unitario,grupo,
                especificaciones,usos)
               VALUES (?,?,?,0,?,?,0)""",
            (descripcion, unidad, rendimiento, grupo,
             'APU técnico referencial. Rendimiento y composición por validar '
             'según especificaciones y condiciones de obra. Los precios de '
             'materiales/equipos están pendientes; el costo-hora de mano de '
             'obra no se calcula hasta validar salario, jornada, IESS y '
             'beneficios. No usar el costo mostrado como oferta.')
        )
        cu_id = cur.lastrowid
        for tipo, codigo_recurso, cantidad, cuadrilla in componentes:
            codigo_final = ALIAS_MO.get(codigo_recurso, codigo_recurso) if tipo == 'MO' else codigo_recurso
            rid = recursos.get((tipo, codigo_final))
            if rid is None:
                raise RuntimeError(
                    f'Componente APU sin recurso: {tipo}/{codigo_recurso} -> {codigo_final}'
                )
            conn.execute(
                """INSERT INTO biblioteca_acu_items
                   (cu_id,recurso_id,cuadrilla,cantidad,precio)
                   VALUES (?,?,?,?,NULL)""",
                (cu_id, rid, cuadrilla, cantidad)
            )

    return {
        'mano_obra': len(SALARIOS) + 1,
        'materiales': len(MATERIALES),
        'equipos': len(EQUIPOS),
        'apus': len(APUS),
        'componentes_apu': sum(len(x[5]) for x in APUS),
    }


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
    resumen = sembrar_catalogo(conn)
    conn.commit()
    conn.execute('VACUUM')
    conn.close()
    os.replace(tmp, DESTINO)
    print('escrito', DESTINO, os.path.getsize(DESTINO), 'bytes', resumen)


if __name__ == '__main__':
    main()
