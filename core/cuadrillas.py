# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Marco Sumari
# This file is part of IngePresupuestos — https://ingepresupuestos.com
# Software libre bajo la GNU GPL v3 o posterior. Ver el archivo LICENSE.
"""Categorías de mano de obra con FSR y cuadrillas (issue #76).

Cadena: parámetros del proyecto → FSR y salario real de cada categoría →
costo de cada cuadrilla → ACU que las usan (y, por la cascada de
`_recalcular_pu`, las partidas que usan esos básicos).

Modelo, por proyecto (como las sub-partidas):
- `fsr_parametros`: los `core.fsr.ParametrosFSR` del proyecto, en JSON.
- `mo_categorias`: salario nominal diario y, si el usuario lo trae hecho,
  un FSR manual con su procedencia.
- `cuadrillas` y `cuadrilla_miembros`: categorías con su cantidad.

Cada categoría y cada cuadrilla ES un recurso de mano de obra (tipo MO,
unidad «jor») cuyo precio deriva del cálculo. No es una sub-partida: la
cuadrilla suele ir DENTRO de un básico (concreto hecho en obra) y las
sub-partidas tienen un solo nivel; y como recurso MO entra en la base de la
herramienta menor (%MO), que es lo que pide la metodología. Al ser «jor»,
la cantidad se deriva igual que cualquier MO por día: cuadrilla / rendimiento
(consumo = 1/R jornadas por unidad).

El precio es derivado: si alguien lo edita a mano en el ACU, el próximo
recálculo lo vuelve a poner.
"""
from __future__ import annotations

import json
import sqlite3

from core import fsr as F
from utils.i18n import tr

TABLAS_SQL = """
CREATE TABLE IF NOT EXISTS fsr_parametros (
    proyecto_id INTEGER PRIMARY KEY REFERENCES proyectos(id) ON DELETE CASCADE,
    datos TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS mo_categorias (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    proyecto_id INTEGER NOT NULL REFERENCES proyectos(id) ON DELETE CASCADE,
    recurso_id INTEGER,
    descripcion TEXT NOT NULL,
    salario_nominal REAL NOT NULL DEFAULT 0,
    fsr_manual REAL,
    procedencia TEXT DEFAULT '',
    fsr REAL,
    salario_real REAL,
    error TEXT DEFAULT '',
    factor_sbu REAL,              -- Ecuador: si hay factor, salario = SBU x factor
    catalogo_codigo TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS cuadrillas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    proyecto_id INTEGER NOT NULL REFERENCES proyectos(id) ON DELETE CASCADE,
    recurso_id INTEGER,
    descripcion TEXT NOT NULL,
    costo REAL
);
CREATE TABLE IF NOT EXISTS cuadrilla_miembros (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    cuadrilla_id INTEGER NOT NULL REFERENCES cuadrillas(id) ON DELETE CASCADE,
    categoria_id INTEGER NOT NULL REFERENCES mo_categorias(id),
    cantidad REAL NOT NULL DEFAULT 1
);
CREATE INDEX IF NOT EXISTS idx_mo_categorias_proy ON mo_categorias(proyecto_id);
CREATE INDEX IF NOT EXISTS idx_cuadrillas_proy ON cuadrillas(proyecto_id);
CREATE INDEX IF NOT EXISTS idx_cuadrilla_miembros ON cuadrilla_miembros(cuadrilla_id);
"""

UNIDAD = 'jor'
UNIDAD_HORA = 'hh'
INDICE_MO = '47'


def migrar(conn):
    """Columnas nuevas en bases que ya existían (idempotente)."""
    cols = {r[1] for r in conn.execute("PRAGMA table_info(mo_categorias)")}
    if 'factor_sbu' not in cols:
        conn.execute("ALTER TABLE mo_categorias ADD COLUMN factor_sbu REAL")
    if 'catalogo_codigo' not in cols:
        conn.execute("ALTER TABLE mo_categorias ADD COLUMN catalogo_codigo TEXT DEFAULT ''")


MODOS_RENDIMIENTO = ('dia', 'hora')   # unidades por día · horas por unidad


def modo_rendimiento(conn, proyecto_id) -> str:
    """Cómo se expresa el rendimiento del proyecto: 'dia' (unidades por día,
    como en el programa original) u 'hora' (horas por unidad)."""
    r = conn.execute("SELECT modo_rendimiento FROM proyectos WHERE id=?",
                     (proyecto_id,)).fetchone()
    return r[0] if r and r[0] in MODOS_RENDIMIENTO else 'dia'


def fijar_modo_rendimiento(conn, proyecto_id, modo) -> list[int]:
    """Elige el modo y recalcula (la unidad de la mano de obra derivada pasa
    de jornal a hora, o al revés). Devuelve las partidas recalculadas."""
    if modo not in MODOS_RENDIMIENTO:
        raise ValueError(tr("Modo de rendimiento no válido."))
    from core.partidas_ops import aplicar_rendimiento, jornada_de
    from core.database import partida_global
    antes = modo_rendimiento(conn, proyecto_id)
    conn.execute("UPDATE proyectos SET modo_rendimiento=? WHERE id=?", (modo, proyecto_id))
    afectadas = set(recalcular(conn, proyecto_id))
    # El mismo trabajo tiene que costar lo mismo: unidades/día ↔ horas/unidad
    # son inversos (h/u = jornada / u/día), así que se convierte el rendimiento
    # de cada partida y se vuelve a derivar la cantidad de su cuadrilla.
    if modo != antes:
        jornada = jornada_de(conn, proyecto_id)
        # sub-partidas: incluidas (también tienen rendimiento y cuadrilla)
        for pa in conn.execute(
                "SELECT id, unidad, rendimiento FROM partidas"
                " WHERE proyecto_id=? AND COALESCE(es_titulo,0)=0",
                (proyecto_id,)).fetchall():
            if partida_global(pa['unidad']):
                continue
            rend = pa['rendimiento'] or 0
            nuevo = round(jornada / rend, 6) if rend > 0 else 0
            aplicar_rendimiento(conn, pa['id'], nuevo)
            afectadas.add(pa['id'])
    return sorted(afectadas)


def unidad_mo(p: F.ParametrosFSR) -> str:
    """Unidad del recurso derivado: hora-hombre si el precio es por hora."""
    return UNIDAD_HORA if (p.metodo == F.METODO_EC and p.ec_horas_unidad == 1) else UNIDAD


# ── Parámetros ───────────────────────────────────────────────────────────────

def parametros(conn, proyecto_id) -> F.ParametrosFSR:
    r = conn.execute("SELECT datos FROM fsr_parametros WHERE proyecto_id=?",
                     (proyecto_id,)).fetchone()
    try:
        datos = json.loads(r[0]) if r else {}
    except (TypeError, ValueError):
        datos = {}
    if r is None:
        m = _metodo_por_pais(conn, proyecto_id)
        if m in (F.METODO_INCIDENCIAS, F.METODO_EC):
            datos = {'metodo': m}
    p = F.ParametrosFSR.de_dict(datos)
    if p.metodo == F.METODO_EC:
        _traer_normativa_ec(conn, proyecto_id, p)
    return p


def _fecha_proyecto(conn, proyecto_id):
    """Fecha con la que se buscan los valores vigentes: el inicio de obra si
    es una fecha válida (así un proyecto no cambia solo al pasar el año); si
    no, hoy."""
    from datetime import date
    r = conn.execute("SELECT fecha_inicio FROM proyectos WHERE id=?",
                     (proyecto_id,)).fetchone()
    try:
        return date.fromisoformat((r[0] or '').strip()[:10]).isoformat()
    except (TypeError, ValueError):
        return None


def _traer_normativa_ec(conn, proyecto_id, p: F.ParametrosFSR):
    """Pone en `p` los valores vigentes de `core.normativa_ec` (SBU, IESS…) y
    las horas de la unidad según el modo de rendimiento del proyecto."""
    from core import normativa_ec as N
    v = N.valores_vigentes(conn, _fecha_proyecto(conn, proyecto_id), proyecto_id)
    p.ec_sbu = v['sbu']
    p.ec_decimo_tercero_pct = v['decimo_tercero_pct']
    p.ec_iess_patronal_pct = v['iess_patronal_pct']
    p.ec_fondos_reserva_pct = v['fondos_reserva_pct']
    p.ec_vacaciones_dias = v['vacaciones_dias']
    p.ec_secap_pct = v['secap_pct']
    p.ec_iece_pct = v['iece_pct']
    p.ec_horas_mes = v['horas_mes']
    if modo_rendimiento(conn, proyecto_id) == 'hora':
        p.ec_horas_unidad = 1.0
    else:
        j = conn.execute("SELECT jornada_laboral FROM proyectos WHERE id=?",
                         (proyecto_id,)).fetchone()
        p.ec_horas_unidad = float(j[0]) if j and j[0] else 8.0


def _metodo_por_pais(conn, proyecto_id) -> str:
    """Método de fábrica de un proyecto que nunca guardó parámetros: en
    Argentina, las cargas sociales UOCRA. Solo si aún no tiene categorías:
    las que ya existen se calcularon con el de México y no deben moverse
    solas."""
    from core import paises
    pais = paises.pais_actual()
    if pais not in ('AR', 'EC'):
        return F.METODO_MX
    hay = conn.execute("SELECT 1 FROM mo_categorias WHERE proyecto_id=? LIMIT 1",
                       (proyecto_id,)).fetchone()
    if hay:
        return F.METODO_MX
    return F.METODO_EC if pais == 'EC' else F.METODO_INCIDENCIAS


def guardar_parametros(conn, proyecto_id, p: F.ParametrosFSR) -> list[int]:
    """Graba y recalcula. Devuelve las partidas cuyo PU se recalculó."""
    F.validar(p)
    conn.execute("INSERT OR REPLACE INTO fsr_parametros (proyecto_id, datos)"
                 " VALUES (?,?)", (proyecto_id, json.dumps(p.a_dict())))
    return recalcular(conn, proyecto_id)


# ── Recursos derivados ───────────────────────────────────────────────────────

def _recurso(conn, recurso_id, descripcion, precio, unidad=None) -> int:
    """El recurso MO de una categoría o cuadrilla (jornal u hora-hombre); lo
    crea si falta (p. ej. lo borraron del catálogo). Sin `unidad`, un recurso
    que ya existe conserva la suya."""
    if recurso_id and conn.execute("SELECT 1 FROM recursos WHERE id=?",
                                   (recurso_id,)).fetchone():
        if unidad:
            conn.execute("UPDATE recursos SET descripcion=?, precio=?, unidad=? WHERE id=?",
                         (descripcion, precio or 0, unidad, recurso_id))
        else:
            conn.execute("UPDATE recursos SET descripcion=?, precio=? WHERE id=?",
                         (descripcion, precio or 0, recurso_id))
        return recurso_id
    from core.database import _siguiente_codigo_inei
    return conn.execute(
        "INSERT INTO recursos (codigo, descripcion, tipo, unidad, precio, indice_inei)"
        " VALUES (?,?,'MO',?,?,?)",
        (_siguiente_codigo_inei(conn, INDICE_MO), descripcion, unidad or UNIDAD,
         precio or 0, INDICE_MO)).lastrowid


def _llevar_precio(conn, proyecto_id, recurso_id, precio) -> set[int]:
    from core.database import unificar_precio_recurso
    if not conn.execute(
            "SELECT 1 FROM acu_items ai JOIN partidas p ON p.id=ai.partida_id"
            " WHERE ai.recurso_id=? AND p.proyecto_id=? LIMIT 1",
            (recurso_id, proyecto_id)).fetchone():
        return set()
    return set(unificar_precio_recurso(conn, proyecto_id, recurso_id, precio))


def recalcular(conn, proyecto_id) -> list[int]:
    """Salario real de cada categoría, costo de cada cuadrilla y los ACU que
    los usan. Sin commit. Una categoría que no se puede calcular guarda el
    motivo en `error` y su precio no se toca (no se pone a cero)."""
    p = parametros(conn, proyecto_id)
    unidad = unidad_mo(p)
    afectadas: set[int] = set()
    sr_de: dict[int, float | None] = {}
    for c in conn.execute("SELECT * FROM mo_categorias WHERE proyecto_id=?",
                          (proyecto_id,)).fetchall():
        sn = c['salario_nominal']
        if p.metodo == F.METODO_EC and c['factor_sbu'] is not None:
            sn = round(p.ec_sbu * c['factor_sbu'], 4)       # sigue al SBU vigente
            conn.execute("UPDATE mo_categorias SET salario_nominal=? WHERE id=?",
                         (sn, c['id']))
        try:
            fsr, sr = F.salario_real(sn, p, c['fsr_manual'])
            error = ''
        except ValueError as e:
            fsr, sr, error = None, None, str(e)
        sr_de[c['id']] = sr
        rid = _recurso(conn, c['recurso_id'], c['descripcion'],
                       sr if sr is not None else c['salario_real'], unidad)
        conn.execute("UPDATE mo_categorias SET recurso_id=?, fsr=?, salario_real=?,"
                     " error=? WHERE id=?",
                     (rid, fsr, sr if sr is not None else c['salario_real'], error,
                      c['id']))
        if sr is not None:
            afectadas |= _llevar_precio(conn, proyecto_id, rid, sr)
    for q in conn.execute("SELECT * FROM cuadrillas WHERE proyecto_id=?",
                          (proyecto_id,)).fetchall():
        miembros = conn.execute("SELECT categoria_id, cantidad FROM cuadrilla_miembros"
                                " WHERE cuadrilla_id=?", (q['id'],)).fetchall()
        if any(sr_de.get(m['categoria_id']) is None for m in miembros):
            costo = None     # alguna categoría sin salario real: no inventar
        else:
            costo = F.costo_cuadrilla(
                [(m['cantidad'], sr_de[m['categoria_id']]) for m in miembros])
        rid = _recurso(conn, q['recurso_id'], q['descripcion'],
                       costo if costo is not None else q['costo'], unidad)
        conn.execute("UPDATE cuadrillas SET recurso_id=?, costo=COALESCE(?, costo)"
                     " WHERE id=?", (rid, costo, q['id']))
        if costo is not None:
            afectadas |= _llevar_precio(conn, proyecto_id, rid, costo)
    return sorted(afectadas)


# ── Categorías ───────────────────────────────────────────────────────────────

def _desc_libre(conn, proyecto_id, descripcion, excluir=None):
    """La descripción no debe repetirse entre categorías y cuadrillas del
    proyecto: en el ACU se ven igual (son recursos MO en jornadas)."""
    d = (descripcion or '').strip()
    if not d:
        raise ValueError(tr("Escriba una descripción."))
    for tabla in ('mo_categorias', 'cuadrillas'):
        for r in conn.execute(
                f"SELECT id FROM {tabla} WHERE proyecto_id=?"
                " AND UPPER(TRIM(descripcion))=?", (proyecto_id, d.upper())):
            if excluir != (tabla, r[0]):
                raise ValueError(tr("Ya hay una categoría o cuadrilla con esa "
                                    "descripción en el proyecto."))
    return d


def _validar_categoria(salario_nominal, fsr_manual):
    if (salario_nominal or 0) < 0:
        raise ValueError(tr("El salario nominal no puede ser negativo."))
    if fsr_manual is not None and fsr_manual <= 0:
        raise ValueError(tr("El FSR manual debe ser mayor que cero."))


def listar_categorias(conn, proyecto_id) -> list[dict]:
    return [dict(r) for r in conn.execute(
        "SELECT c.*, (SELECT COUNT(*) FROM cuadrilla_miembros m"
        "              WHERE m.categoria_id=c.id) AS n_cuadrillas"
        "  FROM mo_categorias c WHERE c.proyecto_id=? ORDER BY c.descripcion, c.id",
        (proyecto_id,))]


def crear_categoria(conn, proyecto_id, descripcion, salario_nominal,
                    fsr_manual=None, procedencia='') -> int:
    d = _desc_libre(conn, proyecto_id, descripcion)
    _validar_categoria(salario_nominal, fsr_manual)
    # Fija el método de fábrica antes de la primera categoría: después ya
    # no se deduciría por país (ver `_metodo_por_pais`).
    conn.execute("INSERT OR IGNORE INTO fsr_parametros (proyecto_id, datos)"
                 " VALUES (?,?)", (proyecto_id,
                                   json.dumps(parametros(conn, proyecto_id).a_dict())))
    cid = conn.execute(
        "INSERT INTO mo_categorias (proyecto_id, descripcion, salario_nominal,"
        " fsr_manual, procedencia) VALUES (?,?,?,?,?)",
        (proyecto_id, d, salario_nominal or 0, fsr_manual, procedencia or '')).lastrowid
    recalcular(conn, proyecto_id)
    return cid


def crear_categoria_desde_catalogo(conn, proyecto_id, codigo) -> int:
    """Categoría del proyecto a partir del catálogo de salarios de la
    construcción (`core.normativa_ec`). Si la entrada trae factor sobre el
    SBU, la categoría lo sigue cuando el SBU cambie."""
    from core import normativa_ec as N
    e = N.salario_del_catalogo(conn, codigo, _fecha_proyecto(conn, proyecto_id), proyecto_id)
    cid = crear_categoria(conn, proyecto_id, e['nombre'], e['salario'],
                          procedencia=e['fuente'] or f"Catálogo {codigo}")
    conn.execute("UPDATE mo_categorias SET factor_sbu=?, catalogo_codigo=? WHERE id=?",
                 (e['factor_sbu'], codigo, cid))
    recalcular(conn, proyecto_id)
    return cid


def editar_categoria(conn, cat_id, descripcion, salario_nominal,
                     fsr_manual=None, procedencia='') -> list[int]:
    c = conn.execute("SELECT * FROM mo_categorias WHERE id=?", (cat_id,)).fetchone()
    if not c:
        raise ValueError(tr("La categoría ya no existe."))
    d = _desc_libre(conn, c['proyecto_id'], descripcion, excluir=('mo_categorias', cat_id))
    _validar_categoria(salario_nominal, fsr_manual)
    conn.execute("UPDATE mo_categorias SET descripcion=?, salario_nominal=?,"
                 " fsr_manual=?, procedencia=? WHERE id=?",
                 (d, salario_nominal or 0, fsr_manual, procedencia or '', cat_id))
    return recalcular(conn, c['proyecto_id'])


def _usos_recurso(conn, recurso_id) -> int:
    return conn.execute("SELECT COUNT(DISTINCT partida_id) FROM acu_items"
                        " WHERE recurso_id=?", (recurso_id,)).fetchone()[0]


def _borrar_recurso(conn, recurso_id):
    """El recurso derivado se va con su ficha; si otra tabla lo referencia
    (biblioteca, requerimientos…), se queda en el catálogo."""
    if not recurso_id:
        return
    conn.execute("SAVEPOINT borrar_recurso")
    try:
        conn.execute("DELETE FROM recursos WHERE id=?", (recurso_id,))
    except sqlite3.IntegrityError:
        conn.execute("ROLLBACK TO borrar_recurso")
    conn.execute("RELEASE borrar_recurso")


def eliminar_categoria(conn, cat_id):
    c = conn.execute("SELECT * FROM mo_categorias WHERE id=?", (cat_id,)).fetchone()
    if not c:
        return
    n = conn.execute("SELECT COUNT(*) FROM cuadrilla_miembros WHERE categoria_id=?",
                     (cat_id,)).fetchone()[0]
    if n:
        raise ValueError(tr("La categoría está en {n} cuadrillas: quítela de ellas "
                            "primero.").format(n=n))
    if c['recurso_id'] and _usos_recurso(conn, c['recurso_id']):
        raise ValueError(tr("La categoría se usa en {n} análisis: quítela de ellos "
                            "primero.").format(n=_usos_recurso(conn, c['recurso_id'])))
    conn.execute("DELETE FROM mo_categorias WHERE id=?", (cat_id,))
    _borrar_recurso(conn, c['recurso_id'])


def desglose(conn, cat_id) -> dict | None:
    """El cálculo completo de la categoría (`core.fsr.calcular`), o None si
    tiene FSR manual. ValueError si no se puede calcular."""
    c = conn.execute("SELECT * FROM mo_categorias WHERE id=?", (cat_id,)).fetchone()
    if not c or c['fsr_manual'] is not None:
        return None
    return F.calcular(c['salario_nominal'], parametros(conn, c['proyecto_id']))


# ── Cuadrillas ───────────────────────────────────────────────────────────────

def listar_cuadrillas(conn, proyecto_id) -> list[dict]:
    return [dict(r) for r in conn.execute(
        "SELECT q.*, (SELECT COUNT(DISTINCT ai.partida_id) FROM acu_items ai"
        "              WHERE ai.recurso_id=q.recurso_id) AS n_usos"
        "  FROM cuadrillas q WHERE q.proyecto_id=? ORDER BY q.descripcion, q.id",
        (proyecto_id,))]


def miembros(conn, cuad_id) -> list[dict]:
    return [dict(r) for r in conn.execute(
        "SELECT m.categoria_id, m.cantidad, c.descripcion, c.salario_real"
        "  FROM cuadrilla_miembros m JOIN mo_categorias c ON c.id=m.categoria_id"
        " WHERE m.cuadrilla_id=? ORDER BY m.id", (cuad_id,))]


def _poner_miembros(conn, proyecto_id, cuad_id, lista):
    """`lista` = [(categoria_id, cantidad)]; las de cantidad 0 no entran."""
    lista = [(int(c), float(q or 0)) for c, q in lista]
    if any(q < 0 for _c, q in lista):
        raise ValueError(tr("Las cantidades y los salarios de la cuadrilla no "
                            "pueden ser negativos."))
    lista = [(c, q) for c, q in lista if q > 0]
    if not lista:
        raise ValueError(tr("La cuadrilla necesita al menos una categoría con "
                            "cantidad mayor que cero."))
    propias = {r[0] for r in conn.execute(
        "SELECT id FROM mo_categorias WHERE proyecto_id=?", (proyecto_id,))}
    if any(c not in propias for c, _q in lista):
        raise ValueError(tr("Elija categorías de este proyecto."))
    conn.execute("DELETE FROM cuadrilla_miembros WHERE cuadrilla_id=?", (cuad_id,))
    conn.executemany("INSERT INTO cuadrilla_miembros (cuadrilla_id, categoria_id,"
                     " cantidad) VALUES (?,?,?)", [(cuad_id, c, q) for c, q in lista])


def crear_cuadrilla(conn, proyecto_id, descripcion, lista) -> int:
    d = _desc_libre(conn, proyecto_id, descripcion)
    qid = conn.execute("INSERT INTO cuadrillas (proyecto_id, descripcion)"
                       " VALUES (?,?)", (proyecto_id, d)).lastrowid
    _poner_miembros(conn, proyecto_id, qid, lista)
    recalcular(conn, proyecto_id)
    return qid


def editar_cuadrilla(conn, cuad_id, descripcion, lista) -> list[int]:
    q = conn.execute("SELECT * FROM cuadrillas WHERE id=?", (cuad_id,)).fetchone()
    if not q:
        raise ValueError(tr("La cuadrilla ya no existe."))
    d = _desc_libre(conn, q['proyecto_id'], descripcion, excluir=('cuadrillas', cuad_id))
    conn.execute("UPDATE cuadrillas SET descripcion=? WHERE id=?", (d, cuad_id))
    _poner_miembros(conn, q['proyecto_id'], cuad_id, lista)
    return recalcular(conn, q['proyecto_id'])


def eliminar_cuadrilla(conn, cuad_id):
    q = conn.execute("SELECT * FROM cuadrillas WHERE id=?", (cuad_id,)).fetchone()
    if not q:
        return
    if q['recurso_id'] and _usos_recurso(conn, q['recurso_id']):
        raise ValueError(tr("La cuadrilla se usa en {n} análisis: quítela de ellos "
                            "primero.").format(n=_usos_recurso(conn, q['recurso_id'])))
    conn.execute("DELETE FROM cuadrillas WHERE id=?", (cuad_id,))
    _borrar_recurso(conn, q['recurso_id'])


# ── Copias del proyecto (duplicar, .db) ──────────────────────────────────────

def _tablas_en(conn, esquema) -> bool:
    return conn.execute(f"SELECT 1 FROM {esquema}.sqlite_master WHERE type='table'"
                        " AND name='mo_categorias'").fetchone() is not None


def recursos_derivados(conn, proyecto_id, esquema='main') -> set[int]:
    """Los recursos de las categorías y cuadrillas del proyecto."""
    if not _tablas_en(conn, esquema):
        return set()
    return {r[0] for r in conn.execute(
        f"SELECT recurso_id FROM {esquema}.mo_categorias WHERE proyecto_id=?"
        f" UNION SELECT recurso_id FROM {esquema}.cuadrillas WHERE proyecto_id=?",
        (proyecto_id, proyecto_id)) if r[0]}


def copiar(conn, pid_src, pid_dst, *, esquema='main', map_recurso=None,
           adoptar=False) -> dict[int, int]:
    """Copia parámetros, categorías, cuadrillas y miembros de `pid_src`
    (en `esquema`, p. ej. 'src' para un .db adjunto) a `pid_dst`, cuyas
    líneas de ACU ya están copiadas.

    Cada proyecto es dueño de sus recursos derivados (si no, renombrar o
    recalcular en uno movería el otro). `map_recurso` dice a qué recurso
    apuntan hoy esas líneas en el destino (sin él, al mismo id si es la
    misma BD). Con
    `adoptar`, ese recurso ya es exclusivo de la copia (el importador lo
    creó aparte) y se queda; si no, se crea uno nuevo y las líneas del
    proyecto destino pasan a él. Devuelve {recurso origen: recurso copia}.
    Sin commit."""
    if not _tablas_en(conn, esquema):
        return {}
    map_recurso = map_recurso or {}
    nuevo_rec: dict[int, int] = {}

    def _rec(old_rid, descripcion, precio):
        # Desde otro archivo, un id sin mapear no significa nada aquí.
        cur = (map_recurso.get(old_rid) if esquema != 'main'
               else map_recurso.get(old_rid, old_rid)) if old_rid else None
        if adoptar and cur and conn.execute(
                "SELECT 1 FROM recursos WHERE id=?", (cur,)).fetchone():
            rid = _recurso(conn, cur, descripcion, precio)
        else:
            rid = _recurso(conn, None, descripcion, precio)
            if cur:
                conn.execute(
                    "UPDATE acu_items SET recurso_id=? WHERE recurso_id=?"
                    " AND partida_id IN (SELECT id FROM partidas WHERE proyecto_id=?)",
                    (rid, cur, pid_dst))
        if old_rid:
            nuevo_rec[old_rid] = rid
        return rid

    r = conn.execute(f"SELECT datos FROM {esquema}.fsr_parametros WHERE proyecto_id=?",
                     (pid_src,)).fetchone()
    if r:
        conn.execute("INSERT OR REPLACE INTO fsr_parametros (proyecto_id, datos)"
                     " VALUES (?,?)", (pid_dst, r[0]))
    map_cat: dict[int, int] = {}
    for c in conn.execute(f"SELECT * FROM {esquema}.mo_categorias WHERE proyecto_id=?"
                          " ORDER BY id", (pid_src,)).fetchall():
        rid = _rec(c['recurso_id'], c['descripcion'], c['salario_real'])
        map_cat[c['id']] = conn.execute(
            "INSERT INTO mo_categorias (proyecto_id, recurso_id, descripcion,"
            " salario_nominal, fsr_manual, procedencia, fsr, salario_real, error)"
            " VALUES (?,?,?,?,?,?,?,?,?)",
            (pid_dst, rid, c['descripcion'], c['salario_nominal'], c['fsr_manual'],
             c['procedencia'], c['fsr'], c['salario_real'], c['error'])).lastrowid
    for q in conn.execute(f"SELECT * FROM {esquema}.cuadrillas WHERE proyecto_id=?"
                          " ORDER BY id", (pid_src,)).fetchall():
        rid = _rec(q['recurso_id'], q['descripcion'], q['costo'])
        qid = conn.execute(
            "INSERT INTO cuadrillas (proyecto_id, recurso_id, descripcion, costo)"
            " VALUES (?,?,?,?)", (pid_dst, rid, q['descripcion'], q['costo'])).lastrowid
        conn.executemany(
            "INSERT INTO cuadrilla_miembros (cuadrilla_id, categoria_id, cantidad)"
            " VALUES (?,?,?)",
            [(qid, map_cat[m['categoria_id']], m['cantidad']) for m in conn.execute(
                f"SELECT categoria_id, cantidad FROM {esquema}.cuadrilla_miembros"
                " WHERE cuadrilla_id=? ORDER BY id", (q['id'],))
             if m['categoria_id'] in map_cat])
    return nuevo_rec
