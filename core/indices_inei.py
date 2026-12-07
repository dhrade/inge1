# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Marco Sumari
# This file is part of IngePresupuestos — https://ingepresupuestos.com
# Software libre bajo la GNU GPL v3 o posterior. Ver el archivo LICENSE.
"""core.indices_inei — catálogo editable de índices de precios de la construcción.

Presupuesto Ec no trae datos de ninguna institución ni consulta fuentes
externas: el usuario carga sus índices (INEC u otra fuente que le exija el
contrato) a mano, desde Excel/CSV o JSON. El nombre del módulo y de las tablas
(`indices_inei*`) es histórico; internamente son un catálogo genérico.

Tablas:
    - ``indices_inei``         : catálogo de códigos de índice (lo arma el usuario)
    - ``indices_inei_areas``   : áreas / regiones (empieza con «Nacional»)
    - ``indices_inei_valores`` : serie histórica (codigo · año · mes · área · valor)

Una sola serie (`SERIE_ACTUAL`). Exporta e importa JSON para pasar los índices
de una instalación a otra.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from core.database import get_db


# ── Códigos de índice ────────────────────────────────────────────────────────
# Casi todos son dos dígitos, pero la RJ 016-2026-INEI creó el **47-1** («Mano
# de obra de alta especialización (incluye leyes sociales)», art. 7), que va
# con su guion en las tablas. Los lectores lo descartaban (no es `isdigit`) o,
# peor, lo recortaban a «47» y su valor pisaba el de la mano de obra común.
# UNA sola regla para todos los que leen o validan un código: esta.
_RE_CODIGO = re.compile(r'^\s*(\d{1,9})(?:\.0+)?(?:\s*-\s*(\d)(?!\d))?')


def codigo_iu(valor) -> str:
    """Forma canónica de un código: 7 → '07', '7.0' → '07', '47 - 1' → '47-1'.
    Lo que no empieza por un código se devuelve como venía (sin espacios).
    Tolera colas de texto («01 - Aceite» → '01')."""
    t = str(valor if valor is not None else '').strip()
    m = _RE_CODIGO.match(t)
    if not m:
        return t
    digitos = m.group(1)
    # Se conserva la convención de dos dígitos para códigos heredados, pero
    # los códigos IPCO de 9 dígitos se guardan íntegros y con ceros iniciales.
    base = f"{int(digitos):02d}" if len(digitos) <= 2 else digitos
    return f"{base}-{m.group(2)}" if m.group(2) else base


def es_codigo_iu(valor) -> bool:
    """Código completo: hasta 9 dígitos IPCO o formato legado NN-N."""
    t = str(valor if valor is not None else '').strip()
    return bool(re.fullmatch(r'\d{1,9}(?:\s*-\s*\d)?', t))


# ── Serie única y catálogo editable ──────────────────────────────────────────
# Presupuesto Ec no trae índices de ninguna institución: el catálogo, las áreas
# y los valores los carga el usuario (a mano, por Excel/CSV o JSON) desde la
# fuente que corresponda a su contrato —INEC u otra— y quedan en SU base.
# Hay UNA sola serie. Las tablas conservan la columna `serie` (forma parte de la
# clave) para no romper bases ya creadas; `SERIE_1992` y `SERIE_2025` quedan
# como alias de la serie única por compatibilidad.
SERIE_EC = 'EC'
SERIE_ACTUAL = SERIE_EC
SERIE_1992 = SERIE_2025 = SERIE_EC

# Una sola área al empezar; el usuario agrega las que necesite (regiones,
# ciudades, «Nacional»…).
AREAS_INICIALES: list[tuple[str, str]] = [("01", "Nacional")]

# No se precargan códigos genéricos por tipo de recurso. Los códigos
# deben proceder del IPCO/INEC o de la referencia contractual calificada.
# La instalación inicia sin índices para evitar que códigos heredados de Perú
# se interpreten como índices ecuatorianos válidos.
INDICES_INICIALES: list[tuple[str, str]] = []


def series_disponibles() -> list[tuple[str, str]]:
    """[(clave, nombre)] de las series. Solo hay una."""
    return [(SERIE_EC, 'Índices del proyecto (editable)')]


def serie_de(anio=None, mes=None) -> str:
    """Serie de un período. Con una sola serie siempre es la misma; se conserva
    la función porque la fórmula polinómica y los reportes la consultan."""
    return SERIE_ACTUAL


def diccionario_oficial() -> dict[str, str]:
    """Sin diccionario de elementos empaquetado: lo arma el usuario."""
    return {}


SEED_VERSION = 2


def _seed_de(serie: str) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    """(índices, áreas) con los que arranca una serie."""
    return list(INDICES_INICIALES), list(AREAS_INICIALES)


def asegurar_seed(conn=None, serie: str | None = None) -> None:
    """Siembra el catálogo y las áreas de cada serie. Una vez por serie.

    Antes re-insertaba las 72 entradas en CADA arranque con INSERT OR IGNORE,
    así que un índice borrado por el usuario resucitaba al reiniciar. Ahora la
    siembra se salta si `seed_inei_<serie>` ya alcanzó SEED_VERSION, y los
    borrados y renombres del usuario mandan.

    El flag es POR SERIE: incorporar la base 2025 no debe deshacer lo que el
    usuario haya tocado en la de 1992.

    OJO: el alta, la edición y la baja la llaman ANTES de escribir. Si no, un
    borrado hecho sobre una BD donde la semilla todavía no corrió se deshacía
    solo en la siguiente lectura.
    """
    own = conn is None
    if own:
        conn = get_db()
    try:
        series = [serie] if serie else [SERIE_ACTUAL]
        for s in series:
            clave = f"seed_inei_{s}"
            row = conn.execute(
                "SELECT valor FROM configuracion WHERE clave=?", (clave,)
            ).fetchone()
            ya = int((row['valor'] if row else 0) or 0)
            if ya >= SEED_VERSION:
                continue
            # Migración de la semilla anterior: estos cuatro registros eran
            # marcadores genéricos heredados, no índices IPCO. Se desactivan
            # solo si conservan exactamente su nombre original; no se borran
            # históricos ni valores y no se toca ningún índice personalizado.
            if ya < 2 and s == SERIE_EC:
                for codigo, nombre in (
                    ('47', 'Mano de obra'),
                    ('48', 'Maquinaria y equipo'),
                    ('39', 'Materiales (general)'),
                    ('32', 'Transporte y servicios'),
                ):
                    conn.execute(
                        "UPDATE indices_inei SET activo=0 "
                        "WHERE serie=? AND codigo=? AND nombre=?",
                        (s, codigo, nombre)
                    )
            indices, areas = _seed_de(s)
            for codigo, nombre in indices:
                conn.execute(
                    "INSERT OR IGNORE INTO indices_inei (codigo, serie, nombre, activo)"
                    " VALUES (?,?,?,1)", (codigo, s, nombre)
                )
            for i, (codigo, nombre) in enumerate(areas):
                conn.execute(
                    "INSERT OR IGNORE INTO indices_inei_areas "
                    "(codigo, serie, nombre, orden) VALUES (?,?,?,?)",
                    (codigo, s, nombre, i)
                )
            conn.execute(
                "INSERT OR REPLACE INTO configuracion (clave, valor) VALUES (?,?)",
                (clave, str(SEED_VERSION))
            )
        conn.commit()
    finally:
        if own:
            conn.close()






# ── Catálogo: alta, edición y baja ───────────────────────────────────────────
def _norm_codigo(codigo) -> str:
    """Normaliza a la forma canónica del INEC: dos dígitos, '7' → '07'."""
    s = str(codigo or '').strip()
    if not es_codigo_iu(s):
        raise ValueError("Ingresa un código IPCO de hasta 9 dígitos o un código legado válido.")
    return codigo_iu(s)


def catalogo(incluir_inactivos: bool = False, conn=None,
             serie: str = SERIE_ACTUAL) -> list[tuple[str, str]]:
    """El catálogo vigente de una serie, leído de la tabla.

    Fuente única para toda la app: las vistas lo usan para poblar sus combos,
    así que un índice dado de alta aparece en todas sin tocar código.
    """
    own = conn is None
    if own:
        conn = get_db()
    asegurar_seed(conn)
    sql = "SELECT codigo, nombre FROM indices_inei WHERE serie=?"
    if not incluir_inactivos:
        sql += " AND activo=1"
    sql += " ORDER BY codigo"
    rows = conn.execute(sql, (serie,)).fetchall()
    if own:
        conn.close()
    return [(r['codigo'], r['nombre']) for r in rows]


def crear_indice(codigo: str, nombre: str, conn=None,
                 serie: str = SERIE_ACTUAL) -> str:
    """Da de alta un índice unificado. Devuelve el código normalizado."""
    codigo = _norm_codigo(codigo)
    nombre = str(nombre or '').strip()
    if not nombre:
        raise ValueError("El nombre no puede estar vacío.")
    own = conn is None
    if own:
        conn = get_db()
    try:
        asegurar_seed(conn)
        ya = conn.execute(
            "SELECT nombre FROM indices_inei WHERE codigo=? AND serie=?",
            (codigo, serie)
        ).fetchone()
        if ya:
            raise ValueError(f"El índice {codigo} ya existe ({ya['nombre']}).")
        conn.execute(
            "INSERT INTO indices_inei (codigo, serie, nombre, activo)"
            " VALUES (?,?,?,1)", (codigo, serie, nombre)
        )
        conn.commit()
    finally:
        if own:
            conn.close()
    return codigo


def actualizar_indice(codigo: str, nombre: str | None = None,
                      activo: bool | None = None, conn=None,
                      serie: str = SERIE_ACTUAL) -> None:
    """Renombra o activa/desactiva un índice ya existente."""
    codigo = _norm_codigo(codigo)
    sets, params = [], []
    if nombre is not None:
        nombre = str(nombre).strip()
        if not nombre:
            raise ValueError("El nombre no puede estar vacío.")
        sets.append("nombre=?")
        params.append(nombre)
    if activo is not None:
        sets.append("activo=?")
        params.append(1 if activo else 0)
    if not sets:
        return
    params.extend([codigo, serie])
    own = conn is None
    if own:
        conn = get_db()
    try:
        asegurar_seed(conn)
        conn.execute(
            f"UPDATE indices_inei SET {', '.join(sets)} "
            f"WHERE codigo=? AND serie=?", params
        )
        conn.commit()
    finally:
        if own:
            conn.close()


def contar_usos(codigo: str, conn=None, serie: str = SERIE_ACTUAL) -> dict:
    """Qué quedaría colgando si se borra este índice.

    No hay clave foránea desde `recursos` ni desde `formula_monomios`, así que
    borrar no rompe nada a nivel SQL — pero deja insumos apuntando a un código
    que ya no existe. La vista usa esto para avisar antes.
    """
    codigo = _norm_codigo(codigo)
    own = conn is None
    if own:
        conn = get_db()
    try:
        recursos = conn.execute(
            "SELECT COUNT(*) FROM recursos WHERE indice_inei=?", (codigo,)
        ).fetchone()[0]
        valores = conn.execute(
            "SELECT COUNT(*) FROM indices_inei_valores WHERE codigo=? AND serie=?",
            (codigo, serie)
        ).fetchone()[0]
        monomios = conn.execute(
            "SELECT COUNT(*) FROM formula_monomios WHERE indice_inei=?", (codigo,)
        ).fetchone()[0]
    finally:
        if own:
            conn.close()
    return {'recursos': recursos, 'valores': valores, 'monomios': monomios}


def eliminar_indice(codigo: str, borrar_valores: bool = False, conn=None,
                    serie: str = SERIE_ACTUAL) -> None:
    """Baja del catálogo. Con `borrar_valores`, se lleva también su histórico.

    Los insumos que lo usaban NO se tocan: conservan el código para que el
    usuario decida a dónde reasignarlos.
    """
    codigo = _norm_codigo(codigo)
    own = conn is None
    if own:
        conn = get_db()
    try:
        asegurar_seed(conn)
        conn.execute("DELETE FROM indices_inei WHERE codigo=? AND serie=?",
                     (codigo, serie))
        if borrar_valores:
            conn.execute(
                "DELETE FROM indices_inei_valores WHERE codigo=? AND serie=?",
                (codigo, serie)
            )
        conn.commit()
    finally:
        if own:
            conn.close()


def asegurar_codigos(codigos, nombres: dict | None = None, conn=None,
                     serie: str = SERIE_ACTUAL) -> int:
    """Da de alta los códigos que aún no estén en el catálogo. Devuelve cuántos.

    Es lo que hace utilizable la importación del archivo oficial: hasta ahora
    los valores de un código ausente del catálogo SÍ se guardaban en
    `indices_inei_valores` —esa tabla no tiene clave foránea— pero la lista se
    arma desde `indices_inei`, así que quedaban invisibles e inservibles.
    """
    nombres = nombres or {}
    own = conn is None
    if own:
        conn = get_db()
    nuevos = 0
    try:
        for c in codigos:
            try:
                cod = _norm_codigo(c)
            except ValueError:
                continue
            ya = conn.execute(
                "SELECT 1 FROM indices_inei WHERE codigo=? AND serie=?",
                (cod, serie)
            ).fetchone()
            if ya:
                continue
            nombre = (str(nombres.get(cod) or '').strip()
                      or dict(_seed_de(serie)[0]).get(cod) or f"Índice {cod}")
            conn.execute(
                "INSERT INTO indices_inei (codigo, serie, nombre, activo)"
                " VALUES (?,?,?,1)", (cod, serie, nombre)
            )
            nuevos += 1
        conn.commit()
    finally:
        if own:
            conn.close()
    return nuevos


def codigos_huerfanos(conn=None, serie: str = SERIE_ACTUAL) -> list[dict]:
    """Códigos que la app usa pero el catálogo de la serie no define.

    Los clasifica, porque la respuesta correcta es distinta en cada caso:

    * ``descontinuado`` — el código SÍ existía en la relación anterior y el
      INEI lo retiró al reagruparlo (el 22 y el 23, «Cemento Portland Tipo II»
      y «Tipo V», los absorbió el 21). Darlo de alta en la serie nueva sería
      inventar un índice que el INEI no publica y que nunca tendrá valores: lo
      que corresponde es REASIGNAR esos insumos a un código vigente.
    * ``desconocido`` — no figura en ninguna relación oficial. Suele venir de
      bibliotecas importadas: el 99, por ejemplo, son subcontratos.

    El '00' se excluye: no es un índice del INEC sino el centinela que usa
    `core.parte_diario` para lo sin clasificar.
    """
    own = conn is None
    if own:
        conn = get_db()
    try:
        rows = conn.execute(
            """SELECT codigo, SUM(n_recursos) AS n_recursos, SUM(n_valores) AS n_valores
                 FROM (
                   SELECT indice_inei AS codigo, COUNT(*) AS n_recursos, 0 AS n_valores
                     FROM recursos
                    WHERE COALESCE(indice_inei,'') NOT IN ('', '00')
                      AND indice_inei NOT IN (
                          SELECT codigo FROM indices_inei WHERE serie=?)
                    GROUP BY indice_inei
                   UNION ALL
                   SELECT codigo, 0, COUNT(*)
                     FROM indices_inei_valores
                    WHERE serie=? AND codigo NOT IN ('00')
                      AND codigo NOT IN (
                          SELECT codigo FROM indices_inei WHERE serie=?)
                    GROUP BY codigo
                 )
                GROUP BY codigo ORDER BY codigo""", (serie, serie, serie)
        ).fetchall()
    finally:
        if own:
            conn.close()

    otras: dict = {}

    out = []
    for r in rows:
        d = dict(r)
        anterior = otras.get(d['codigo'])
        d['descontinuado'] = anterior is not None
        d['serie_anterior'] = anterior[0] if anterior else ''
        d['nombre_anterior'] = anterior[1] if anterior else ''
        out.append(d)
    return out


# ── Listados ─────────────────────────────────────────────────────────────────
def listar_indices(conn=None, serie: str = SERIE_ACTUAL) -> list[dict]:
    """Devuelve el catálogo con el último valor cargado (de cualquier área)."""
    own = conn is None
    if own:
        conn = get_db()
    asegurar_seed(conn)
    rows = conn.execute(
        """SELECT i.codigo, i.nombre, i.activo,
                  (SELECT COUNT(DISTINCT anio || '-' || mes || '-' || area)
                   FROM indices_inei_valores v
                   WHERE v.codigo = i.codigo AND v.serie = i.serie)
                  AS n_valores,
                  (SELECT anio || '-' || PRINTF('%02d', mes)
                   FROM indices_inei_valores v
                   WHERE v.codigo = i.codigo AND v.serie = i.serie
                   ORDER BY anio DESC, mes DESC LIMIT 1)
                  AS ultimo_periodo,
                  (SELECT valor FROM indices_inei_valores v
                   WHERE v.codigo = i.codigo AND v.serie = i.serie
                   ORDER BY anio DESC, mes DESC LIMIT 1)
                  AS ultimo_valor
           FROM indices_inei i WHERE i.serie=? ORDER BY i.codigo""", (serie,)
    ).fetchall()
    if own:
        conn.close()
    return [dict(r) for r in rows]


def listar_areas(conn=None, serie: str = SERIE_ACTUAL) -> list[dict]:
    """Las áreas geográficas de la serie: 6 en la de 1992, 13 en la de 2025."""
    own = conn is None
    if own:
        conn = get_db()
    asegurar_seed(conn)
    rows = conn.execute(
        "SELECT codigo, nombre, orden FROM indices_inei_areas "
        "WHERE serie=? ORDER BY orden", (serie,)
    ).fetchall()
    if own:
        conn.close()
    return [dict(r) for r in rows]


def obtener_valor(codigo: str, anio: int, mes: int,
                  area: str = '01', serie: str | None = None) -> float | None:
    """Valor de un índice en un período. La serie se deduce de la fecha.

    Deducirla acá es lo que impide el error silencioso de leer un período de
    2024 contra la base Diciembre 2025.
    """
    serie = serie or serie_de(anio, mes)
    conn = get_db()
    try:
        row = conn.execute(
            "SELECT valor FROM indices_inei_valores "
            "WHERE codigo=? AND serie=? AND anio=? AND mes=? AND area=?",
            (str(codigo), serie, int(anio), int(mes), str(area))
        ).fetchone()
    finally:
        conn.close()
    return row['valor'] if row else None


def obtener_matriz(codigo: str, area: str = '01',
                   serie: str = SERIE_ACTUAL) -> dict[int, dict[int, float]]:
    """Histórico de un índice como {año: {mes: valor}}."""
    conn = get_db()
    try:
        rows = conn.execute(
            "SELECT anio, mes, valor FROM indices_inei_valores "
            "WHERE codigo=? AND serie=? AND area=? ORDER BY anio, mes",
            (str(codigo), serie, str(area))
        ).fetchall()
    finally:
        conn.close()
    out: dict[int, dict[int, float]] = {}
    for r in rows:
        out.setdefault(r['anio'], {})[r['mes']] = r['valor']
    return out


# ── Persistencia ─────────────────────────────────────────────────────────────
def guardar_valor(codigo: str, anio: int, mes: int, valor: float,
                  area: str = '01', serie: str | None = None) -> None:
    """Inserta o reemplaza un valor. La serie sale de la fecha si no se indica."""
    serie = serie or serie_de(anio, mes)
    conn = get_db()
    try:
        conn.execute(
            "INSERT OR REPLACE INTO indices_inei_valores "
            "(codigo, serie, anio, mes, area, valor) VALUES (?,?,?,?,?,?)",
            (codigo, serie, int(anio), int(mes), area, float(valor))
        )
        conn.commit()
    finally:
        conn.close()


def guardar_valores(rows: list[dict]) -> tuple[int, int]:
    """Batch upsert. ``rows`` lleva codigo/anio/mes/area/valor y opcional serie.
    Retorna (n_insertados_o_actualizados, n_ignorados_por_error)."""
    conn = get_db()
    ok = 0
    err = 0
    try:
        # Alta automática de los códigos que el catálogo aún no tenga: esta
        # tabla no tiene clave foránea, así que sin esto los valores entraban
        # pero el índice quedaba invisible en la lista.
        por_serie: dict[str, set] = {}
        nombres_por_serie: dict[str, dict] = {}
        for r in rows:
            cod = codigo_iu(r.get('codigo'))
            s = r.get('serie') or serie_de(r.get('anio'), r.get('mes'))
            por_serie.setdefault(s, set()).add(cod)
            if r.get('nombre'):
                nombres_por_serie.setdefault(s, {})[cod] = r['nombre']
        for s, cods in por_serie.items():
            asegurar_codigos(cods, nombres_por_serie.get(s, {}), conn, serie=s)

        for r in rows:
            try:
                codigo = codigo_iu(r.get('codigo'))
                anio = int(r.get('anio') or 0)
                mes = int(r.get('mes') or 0)
                area = str(r.get('area') or '01')
                valor = float(r.get('valor') or 0)
                serie = r.get('serie') or serie_de(anio, mes)
                if not codigo or anio < 1900 or not (1 <= mes <= 12) or valor <= 0:
                    err += 1
                    continue
                conn.execute(
                    "INSERT OR REPLACE INTO indices_inei_valores "
                    "(codigo, serie, anio, mes, area, valor) VALUES (?,?,?,?,?,?)",
                    (codigo, serie, anio, mes, area, valor)
                )
                ok += 1
            except Exception:
                err += 1
        conn.commit()
    finally:
        conn.close()
    return ok, err


def eliminar_valor(codigo: str, anio: int, mes: int, area: str = '01',
                   serie: str | None = None) -> None:
    serie = serie or serie_de(anio, mes)
    conn = get_db()
    try:
        conn.execute(
            "DELETE FROM indices_inei_valores "
            "WHERE codigo=? AND serie=? AND anio=? AND mes=? AND area=?",
            (codigo, serie, anio, mes, area)
        )
        conn.commit()
    finally:
        conn.close()


# ── Importación / Exportación ────────────────────────────────────────────────
MESES_MAP = {
    'enero': 1, 'ene': 1, 'jan': 1, 'january': 1,
    'febrero': 2, 'feb': 2, 'february': 2,
    'marzo': 3, 'mar': 3, 'march': 3,
    'abril': 4, 'abr': 4, 'apr': 4, 'april': 4,
    'mayo': 5, 'may': 5,
    'junio': 6, 'jun': 6, 'june': 6,
    'julio': 7, 'jul': 7, 'july': 7,
    'agosto': 8, 'ago': 8, 'aug': 8, 'august': 8,
    # 'set' es la abreviatura que usa el INEI en sus hojas («Set-2013»),
    # y sin ella se perdía SEPTIEMBRE de todos los años del acumulativo.
    'septiembre': 9, 'setiembre': 9, 'sep': 9, 'sept': 9, 'set': 9,
    'september': 9,
    'octubre': 10, 'oct': 10, 'october': 10,
    'noviembre': 11, 'nov': 11, 'november': 11,
    'diciembre': 12, 'dic': 12, 'dec': 12, 'december': 12,
}


def _parse_mes(texto) -> int | None:
    """Resuelve un encabezado de columna a número de mes (1-12).

    Acepta números (1, 01, 1.0), nombres ('Ene', 'Enero', 'JAN') con o sin
    tildes y acentos. Retorna None si no se puede resolver.
    """
    if texto is None:
        return None
    s = str(texto).strip().lower()
    if not s:
        return None
    s = (s.replace('á', 'a').replace('é', 'e').replace('í', 'i')
           .replace('ó', 'o').replace('ú', 'u'))
    if s in MESES_MAP:
        return MESES_MAP[s]
    try:
        v = int(float(s))
        if 1 <= v <= 12:
            return v
    except Exception:
        pass
    return None












def serie_nombre(serie: str) -> str:
    return dict(series_disponibles()).get(serie, serie)


def _nombre_en_fila(row, cod_str: str, codigo_col: int, mes_cols: dict) -> str:
    """Saca la descripción del índice de una fila con formato libre.

    Dos formas, en orden: pegada al código en la misma celda ('85 - CABLE…')
    o en alguna columna de texto que no sea de meses.
    """
    import re
    resto = re.sub(r'^\d{1,2}\s*[-–.:)]*\s*', '', cod_str).strip()
    if len(resto) >= 3 and not resto.replace('.', '').replace(',', '').isdigit():
        return resto[:120]
    for j, val in enumerate(row):
        if j == codigo_col or j in mes_cols or val is None:
            continue
        s = str(val).strip()
        if len(s) >= 3 and not s.replace('.', '').replace(',', '').isdigit():
            return s[:120]
    return ''


def importar_excel_inei(filepath: str, area: str = '01',
                        anio_override: int | None = None,
                        serie: str | None = None) -> dict:
    """Importa valores de índices desde un Excel.

    Dos formatos, en orden:

    1. **El archivo oficial del INEI** — una hoja por mes y las columnas son
       ÁREAS GEOGRÁFICAS. Se leen todas las hojas y todas las áreas de una sola
       vez, y la serie sale de la base declarada en la cabecera.
    2. **Una planilla libre** — una hoja y las columnas son MESES. Es lo que
       arma un usuario a mano; ahí sí hace falta indicar el `area`.

    Distinguirlos importa: el lector anterior aplicaba SIEMPRE el criterio 2, y
    con el archivo oficial eso significa leer las áreas como si fueran meses.
    """
    try:
        import openpyxl
    except ImportError:
        return {'ok': False, 'msg': "openpyxl no instalado (pip install openpyxl)",
                'rows': [], 'ignorados': 0}

    try:
        wb = openpyxl.load_workbook(filepath, data_only=True)
    except Exception as e:
        return {'ok': False, 'msg': f"No se pudo abrir: {e}",
                'rows': [], 'ignorados': 0}

    return _importar_libre(wb, area, anio_override, serie)


def _importar_libre(wb, area: str, anio_override: int | None,
                    serie: str | None) -> dict:
    """Planilla de formato libre: una sola hoja y las columnas son meses."""
    ws = wb.active
    data = list(ws.iter_rows(values_only=True))
    if not data:
        return {'ok': False, 'msg': "El archivo está vacío.",
                'rows': [], 'ignorados': 0}

    # Detectar año: buscar un texto tipo "ENERO 2026" o "2026"
    anio_detectado = anio_override
    if not anio_detectado:
        import re
        for row in data[:20]:
            for cell in row:
                if cell:
                    m = re.search(r'\b(20\d{2})\b', str(cell))
                    if m:
                        anio_detectado = int(m.group(1))
                        break
            if anio_detectado:
                break

    # Buscar fila de encabezado: la primera con al menos 6 valores que sean
    # meses parseables (o números 1..12)
    header_row_idx = -1
    mes_cols: dict[int, int] = {}   # idx_col → mes (1..12)
    codigo_col = -1
    for i, row in enumerate(data[:30]):
        mes_temp: dict[int, int] = {}
        codigo_temp = -1
        for j, val in enumerate(row):
            mes = _parse_mes(val)
            if mes:
                mes_temp[j] = mes
            elif val and 'codigo' in str(val).lower():
                codigo_temp = j
            elif val and ('indice' in str(val).lower() or 'iu' in str(val).lower()):
                if codigo_temp < 0:
                    codigo_temp = j
        if len(mes_temp) >= 6:
            header_row_idx = i
            mes_cols = mes_temp
            codigo_col = codigo_temp if codigo_temp >= 0 else 0
            break

    if header_row_idx < 0 or not mes_cols:
        return {
            'ok': False,
            'msg': ("No se encontró una tabla con encabezados de mes "
                    "(Ene/Feb/Mar… o 1/2/3…)."),
            'rows': [], 'ignorados': 0,
        }

    rows_out: list[dict] = []
    ignorados = 0
    codigos_encontrados: set[str] = set()
    nombres_encontrados: dict[str, str] = {}
    for row in data[header_row_idx + 1:]:
        if not row:
            continue
        # Código en col codigo_col, soportar valores tipo '01', 1, '1.0', '01 - Aceite'
        cod_raw = row[codigo_col] if codigo_col < len(row) else None
        if cod_raw is None:
            continue
        cod_str = str(cod_raw).strip()
        # Extraer dígitos iniciales
        import re
        m = re.match(r'^(\d{1,2})', cod_str)
        if not m:
            continue
        codigo = codigo_iu(cod_str)     # '47-1' no es el 47
        if not (1 <= int(codigo[:2]) <= 99):
            continue

        # Nombre del índice, para poder dar de alta los que el catálogo no
        # tenga con su descripción real y no con un «Índice 85» pelado.
        nombre = _nombre_en_fila(row, cod_str, codigo_col, mes_cols)
        if nombre:
            nombres_encontrados[codigo] = nombre

        for col_idx, mes in mes_cols.items():
            if col_idx >= len(row):
                continue
            val = row[col_idx]
            if val is None or val == '':
                continue
            try:
                f = float(val)
                if f <= 0:
                    ignorados += 1
                    continue
            except Exception:
                ignorados += 1
                continue
            if not anio_detectado:
                ignorados += 1
                continue
            rows_out.append({
                'codigo': codigo, 'anio': anio_detectado,
                'mes': mes, 'area': area, 'valor': f,
                'serie': serie or serie_de(anio_detectado, mes),
                'nombre': nombres_encontrados.get(codigo, ''),
            })
            codigos_encontrados.add(codigo)

    return {
        'ok': True,
        'msg': f"OK — {len(rows_out)} valores listos para importar.",
        'rows': rows_out,
        'ignorados': ignorados,
        'anio_detectado': anio_detectado,
        'codigos_encontrados': codigos_encontrados,
        'nombres_encontrados': nombres_encontrados,
    }


def exportar_json(filepath: str, area: str | None = None) -> int:
    """Exporta toda la serie a JSON. Si ``area`` no es None, filtra por ella.
    Retorna el número de valores exportados."""
    conn = get_db()
    try:
        q = ("SELECT codigo, anio, mes, area, valor "
             "FROM indices_inei_valores")
        p = []
        if area:
            q += " WHERE area=?"; p.append(area)
        q += " ORDER BY codigo, anio, mes, area"
        rows = [dict(r) for r in conn.execute(q, p).fetchall()]
    finally:
        conn.close()
    payload = {
        'version': 1,
        'tipo': 'indices_inei',
        'area_filtro': area,
        'valores': rows,
    }
    Path(filepath).write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding='utf-8'
    )
    return len(rows)


def importar_json(filepath: str) -> dict:
    """Importa valores desde JSON exportado por ``exportar_json``."""
    try:
        payload = json.loads(Path(filepath).read_text(encoding='utf-8'))
    except Exception as e:
        return {'ok': False, 'msg': f"Archivo inválido: {e}", 'n_ok': 0, 'n_err': 0}
    if payload.get('tipo') != 'indices_inei':
        return {'ok': False, 'msg': "El archivo no es de tipo indices_inei.",
                'n_ok': 0, 'n_err': 0}
    rows = payload.get('valores') or []
    ok, err = guardar_valores(rows)
    return {'ok': True, 'msg': f"{ok} valores importados, {err} ignorados",
            'n_ok': ok, 'n_err': err}




# ─── Pegar desde portapapeles ────────────────────────────────────────────────
def importar_desde_texto(texto: str, area: str = '01',
                          anio_override: int | None = None) -> dict:
    """Parsea contenido tabular (CSV, TSV o tabla pegada desde Excel/web/PDF).

    Soporta los mismos formatos que ``importar_excel_inei`` pero recibe el
    contenido como texto crudo. Detecta separador automáticamente
    (tab, coma, punto y coma, múltiples espacios).
    """
    import csv
    import io
    import re
    import tempfile

    if not texto or not texto.strip():
        return {'ok': False, 'msg': "Nada para pegar.",
                'rows': [], 'ignorados': 0}

    # Detectar separador por mayoría en las primeras 5 líneas
    primeras = "\n".join(texto.splitlines()[:5])
    counts = {
        '\t': primeras.count('\t'),
        ';':  primeras.count(';'),
        ',':  primeras.count(','),
    }
    sep = max(counts, key=counts.get)
    if counts[sep] == 0:
        # Sin separador estándar, tratar de detectar espacios múltiples
        sep_re = re.compile(r' {2,}|\t')
        rows = [sep_re.split(line.strip()) for line in texto.splitlines()
                if line.strip()]
    else:
        rows = list(csv.reader(io.StringIO(texto), delimiter=sep))

    if not rows:
        return {'ok': False, 'msg': "No se pudieron parsear filas.",
                'rows': [], 'ignorados': 0}

    # Escribimos un Excel temporal en memoria para reutilizar el parser robusto
    try:
        import openpyxl
    except ImportError:
        return {'ok': False, 'msg': "openpyxl no instalado.",
                'rows': [], 'ignorados': 0}

    wb = openpyxl.Workbook()
    ws = wb.active
    for r in rows:
        ws.append([c.strip() if isinstance(c, str) else c for c in r])

    tmp = tempfile.NamedTemporaryFile(suffix='.xlsx', delete=False)
    tmp.close()
    try:
        wb.save(tmp.name)
        res = importar_excel_inei(tmp.name, area=area,
                                  anio_override=anio_override)
        res['filas_pegadas'] = len(rows)
        return res
    finally:
        try:
            import os
            os.unlink(tmp.name)
        except Exception:
            pass


# ─── Auto-detección del último archivo INEI ──────────────────────────────────





