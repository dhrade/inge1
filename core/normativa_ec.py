# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Presupuesto Ec (derivado de IngePresupuestos, Marco Sumari)
"""Parámetros normativos de Ecuador: SBU, IVA y cargas sociales.

Cada parámetro se guarda CON su fecha de vigencia, su fuente y un estado, de
modo que un cambio legal (p. ej. el SBU de cada año) es una fila nueva y no
se pierde lo que valía antes:

- `normativa_parametros`: valores globales por (clave, vigente_desde).
- `normativa_proyecto`: valores propios de un proyecto, que mandan sobre los
  globales (p. ej. IVA 5 % o 0 % en un proyecto concreto).

Estados: ``oficial`` (hay fuente oficial citada), ``a_confirmar`` (valor de
partida que el usuario debe verificar) y ``usuario`` (lo puso el usuario).

El módulo no depende de Qt.
"""
from __future__ import annotations

import sqlite3
from datetime import date

TABLAS_SQL = """
CREATE TABLE IF NOT EXISTS normativa_parametros (
    clave TEXT NOT NULL,
    vigente_desde TEXT NOT NULL,          -- AAAA-MM-DD
    valor REAL NOT NULL,
    fuente TEXT DEFAULT '',
    estado TEXT DEFAULT 'usuario',
    nota TEXT DEFAULT '',
    PRIMARY KEY (clave, vigente_desde)
);
CREATE TABLE IF NOT EXISTS normativa_salarios (
    codigo TEXT NOT NULL,                 -- p. ej. el de la estructura ocupacional
    vigente_desde TEXT NOT NULL,          -- AAAA-MM-DD
    nombre TEXT NOT NULL,
    estructura TEXT DEFAULT '',           -- grupo / estructura ocupacional
    factor_sbu REAL,                      -- salario = SBU x factor ...
    salario_fijo REAL,                    -- ... o un monto mensual fijo
    fuente TEXT DEFAULT '',
    estado TEXT DEFAULT 'usuario',
    PRIMARY KEY (codigo, vigente_desde),
    CHECK (factor_sbu IS NOT NULL OR salario_fijo IS NOT NULL)
);
CREATE TABLE IF NOT EXISTS normativa_proyecto (
    proyecto_id INTEGER NOT NULL REFERENCES proyectos(id) ON DELETE CASCADE,
    clave TEXT NOT NULL,
    valor REAL NOT NULL,
    PRIMARY KEY (proyecto_id, clave)
);
"""

OFICIAL, A_CONFIRMAR, USUARIO = 'oficial', 'a_confirmar', 'usuario'

# clave -> (etiqueta, unidad)
CLAVES = {
    'sbu':               ('Salario Básico Unificado (SBU)', 'USD/mes'),
    'iva':               ('IVA', '%'),
    'iess_patronal':     ('Aporte patronal IESS', '%'),
    'iess_personal':     ('Aporte personal IESS (informativo)', '%'),
    'secap':             ('Aporte SECAP', '%'),
    'iece':              ('Aporte IECE', '%'),
    'fondos_reserva':    ('Fondos de reserva', '%'),
    'vacaciones_dias':   ('Vacaciones (días por año)', 'días'),
    'decimo_tercero':    ('Décimo tercero (1/12 de la remuneración)', '%'),
    'horas_mes':         ('Horas pagadas por mes', 'h'),
    'formula_max_componentes': ('Fórmula polinómica: máximo de componentes principales', 'n.º'),
    'formula_min_incidencia':  ('Fórmula polinómica: incidencia mínima por monomio', '%'),
    'formula_max_formulas':    ('Fórmula polinómica: máximo de fórmulas por obra', 'n.º'),
}

# Claves que el usuario puede fijar por proyecto.
CLAVES_POR_PROYECTO = ('sbu', 'iva', 'iess_patronal', 'secap', 'iece',
                       'fondos_reserva', 'vacaciones_dias', 'horas_mes',
                       'formula_max_componentes', 'formula_min_incidencia',
                       'formula_max_formulas')

# Valores de partida. Cada uno lleva su fuente; los no verificados van como
# `a_confirmar` y la interfaz los muestra así.
_DEFECTO = [
    ('sbu', '2026-01-01', 482.0, OFICIAL,
     'Acuerdo Ministerial MDT-2025-195 (Ministerio del Trabajo, 15-dic-2025; '
     'Registro Oficial Suplemento 187, 18-dic-2025)', ''),
    ('sbu', '2027-01-01', 500.0, A_CONFIRMAR,
     'Decreto Ejecutivo 538 (23-nov-2026) dispone USD 500 desde el 1-ene-2027',
     'Falta el acuerdo ministerial; confirmar al publicarse.'),
    ('iva', '2000-01-01', 15.0, A_CONFIRMAR,
     'Tarifa general indicada por el usuario; la prensa de dic-2025 la reporta en 15 %',
     'Confirmar con el SRI. Editable por proyecto (15 %, 5 %, 0 %).'),
    ('iess_patronal', '2000-01-01', 11.15, OFICIAL,
     'Tabla de tasas de aportación del IESS: sector privado, patronal 11,15 %', ''),
    ('iess_personal', '2000-01-01', 9.45, OFICIAL,
     'Tabla de tasas de aportación del IESS: sector privado, personal 9,45 %',
     'Lo paga el trabajador; no es costo del empleador.'),
    ('secap', '2000-01-01', 0.5, A_CONFIRMAR,
     'Aporte patronal 0,5 % al SECAP (Primicias, 22-abr-2026)',
     'Su vigencia y destino se discuten en 2026; verificar.'),
    ('iece', '2000-01-01', 0.5, A_CONFIRMAR,
     'Aporte patronal 0,5 % al IECE (Primicias, 22-abr-2026)',
     'El IECE dejó de operar en 2015; verificar si se sigue cobrando.'),
    ('fondos_reserva', '2000-01-01', 8.33, OFICIAL,
     'Reglamento para el pago o devolución de los fondos de reserva: 8,33 % '
     'después del primer año', ''),
    ('vacaciones_dias', '2000-01-01', 15.0, A_CONFIRMAR,
     'Código del Trabajo, art. 69 (15 días anuales)',
     'No se pudo leer el texto oficial al cargar este valor.'),
    ('decimo_tercero', '2000-01-01', 100.0 / 12, OFICIAL,
     'Código del Trabajo: doceava parte de la remuneración anual', ''),
    ('horas_mes', '2000-01-01', 240.0, A_CONFIRMAR,
     'Convención: 30 días × 8 h', 'Ajustar a la jornada del proyecto.'),
    ('formula_max_componentes', '2000-01-01', 10.0, OFICIAL,
     'Reglamento General de la LOSNCP, art. 383: los componentes principales '
     '«no excederá de diez»', 'Contrastar con el texto vigente del Reglamento.'),
    ('formula_min_incidencia', '2000-01-01', 5.0, A_CONFIRMAR,
     'Valor de partida de la herramienta (heredado); no se halló un mínimo '
     'en el Reglamento', 'Ajustar a lo que fije el contrato. 0 = sin mínimo.'),
    ('formula_max_formulas', '2000-01-01', 99.0, A_CONFIRMAR,
     'No se halló un tope de fórmulas por obra en el Reglamento',
     'Sin tope práctico; fíjelo si el contrato lo exige.'),
]


def crear_tablas(conn: sqlite3.Connection) -> None:
    conn.executescript(TABLAS_SQL)


def sembrar_defecto(conn: sqlite3.Connection) -> None:
    """Inserta los valores de partida que falten (nunca pisa los del usuario)."""
    crear_tablas(conn)
    for clave, desde, valor, estado, fuente, nota in _DEFECTO:
        conn.execute(
            "INSERT OR IGNORE INTO normativa_parametros "
            "(clave, vigente_desde, valor, fuente, estado, nota) VALUES (?,?,?,?,?,?)",
            (clave, desde, valor, fuente, estado, nota))
    conn.commit()


def _fecha(fecha) -> str:
    if fecha is None:
        return date.today().isoformat()
    return fecha if isinstance(fecha, str) else fecha.isoformat()


def valor(conn, clave: str, fecha=None, proyecto_id: int | None = None) -> float:
    """Valor vigente de `clave` en `fecha` (hoy por omisión). Manda el del
    proyecto si lo tiene; si no, el global más reciente con vigencia ≤ fecha;
    si todavía no hay ninguno, el más antiguo."""
    if clave not in CLAVES:
        raise KeyError(clave)
    if proyecto_id is not None:
        r = conn.execute("SELECT valor FROM normativa_proyecto "
                         "WHERE proyecto_id=? AND clave=?", (proyecto_id, clave)).fetchone()
        if r is not None:
            return float(r[0])
    f = _fecha(fecha)
    r = conn.execute("SELECT valor FROM normativa_parametros WHERE clave=? "
                     "AND vigente_desde<=? ORDER BY vigente_desde DESC LIMIT 1",
                     (clave, f)).fetchone()
    if r is None:
        r = conn.execute("SELECT valor FROM normativa_parametros WHERE clave=? "
                         "ORDER BY vigente_desde ASC LIMIT 1", (clave,)).fetchone()
    if r is None:
        raise LookupError(f"Sin valor para «{clave}». ¿Se sembró la normativa?")
    return float(r[0])


def historial(conn, clave: str) -> list[dict]:
    """Todos los valores de `clave`, del más reciente al más antiguo."""
    return [dict(r) for r in conn.execute(
        "SELECT clave, vigente_desde, valor, fuente, estado, nota "
        "FROM normativa_parametros WHERE clave=? ORDER BY vigente_desde DESC", (clave,))]


def fijar(conn, clave: str, valor_nuevo: float, vigente_desde=None,
          fuente: str = '', nota: str = '') -> None:
    """El usuario fija (o corrige) el valor de `clave` desde una fecha."""
    if clave not in CLAVES:
        raise KeyError(clave)
    if valor_nuevo < 0:
        raise ValueError("El valor no puede ser negativo.")
    conn.execute(
        "INSERT INTO normativa_parametros (clave, vigente_desde, valor, fuente, estado, nota) "
        "VALUES (?,?,?,?,?,?) ON CONFLICT(clave, vigente_desde) DO UPDATE SET "
        "valor=excluded.valor, fuente=excluded.fuente, estado=excluded.estado, "
        "nota=excluded.nota",
        (clave, _fecha(vigente_desde) if vigente_desde else date.today().isoformat(),
         float(valor_nuevo), fuente, USUARIO, nota))
    conn.commit()


def fijar_en_proyecto(conn, proyecto_id: int, clave: str, valor_nuevo: float | None) -> None:
    """Valor propio del proyecto; `None` lo quita y vuelve al global."""
    if clave not in CLAVES_POR_PROYECTO:
        raise KeyError(clave)
    if valor_nuevo is None:
        conn.execute("DELETE FROM normativa_proyecto WHERE proyecto_id=? AND clave=?",
                     (proyecto_id, clave))
    else:
        if valor_nuevo < 0:
            raise ValueError("El valor no puede ser negativo.")
        conn.execute("INSERT INTO normativa_proyecto (proyecto_id, clave, valor) VALUES (?,?,?) "
                     "ON CONFLICT(proyecto_id, clave) DO UPDATE SET valor=excluded.valor",
                     (proyecto_id, clave, float(valor_nuevo)))
    if clave == 'iva' and valor_nuevo is not None:
        conn.execute("UPDATE proyectos SET igv_pct=? WHERE id=?", (float(valor_nuevo), proyecto_id))
    conn.commit()


# ── Cargas sociales y costo de la mano de obra ───────────────────────────────

def calcular_cargas(salario_mensual: float, *, sbu: float, decimo_tercero_pct: float,
                    iess_patronal_pct: float, fondos_reserva_pct: float,
                    vacaciones_dias: float, secap_pct: float, iece_pct: float,
                    fondos_reserva: bool = True, vacaciones: bool = True,
                    secap_iece: bool = True) -> dict:
    """El cálculo de las cargas sobre un salario mensual, sin base de datos.
    Ver `cargas_sociales`, que le pasa los valores vigentes."""
    S = float(salario_mensual)
    if S <= 0:
        raise ValueError("El salario debe ser mayor que cero.")
    conceptos = [
        ('Décimo tercero', S * decimo_tercero_pct / 100),
        ('Décimo cuarto', sbu / 12),
        ('Aporte patronal IESS', S * iess_patronal_pct / 100),
    ]
    if fondos_reserva:
        conceptos.append(('Fondos de reserva', S * fondos_reserva_pct / 100))
    if vacaciones:
        conceptos.append(('Vacaciones', S * vacaciones_dias / 360))
    if secap_iece:
        conceptos.append(('SECAP', S * secap_pct / 100))
        conceptos.append(('IECE', S * iece_pct / 100))
    filas = [(n, round(u, 4), round(u / S * 100, 4)) for n, u in conceptos]
    total = sum(u for _, u in conceptos)
    return {'conceptos': filas, 'total_usd': round(total, 4),
            'total_pct': round(total / S * 100, 4), 'costo_mensual': round(S + total, 4)}


def valores_vigentes(conn, fecha=None, proyecto_id=None) -> dict:
    """Los parámetros de `calcular_cargas` (más horas_mes) a una fecha."""
    v = lambda k: valor(conn, k, fecha, proyecto_id)          # noqa: E731
    return {'sbu': v('sbu'), 'decimo_tercero_pct': v('decimo_tercero'),
            'iess_patronal_pct': v('iess_patronal'), 'fondos_reserva_pct': v('fondos_reserva'),
            'vacaciones_dias': v('vacaciones_dias'), 'secap_pct': v('secap'),
            'iece_pct': v('iece'), 'horas_mes': v('horas_mes')}


def cargas_sociales(conn, salario_mensual: float, fecha=None, proyecto_id=None,
                    *, fondos_reserva: bool = True, vacaciones: bool = True,
                    secap_iece: bool = True) -> dict:
    """Recargos sobre un salario mensual, en USD y en % del salario.

    * Décimo tercero: 1/12 de la remuneración.
    * Décimo cuarto: un SBU al año → SBU/12 por mes (monto fijo, así que su %
      baja cuanto más alto es el salario).
    * Aporte patronal IESS, SECAP e IECE: % de la remuneración.
    * Fondos de reserva: % de la remuneración (desde el segundo año).
    * Vacaciones: días/360 de la remuneración (15 días → 4,17 %).

    Devuelve {'conceptos': [(nombre, usd, pct)], 'total_usd', 'total_pct',
    'costo_mensual'}.
    """
    vv = valores_vigentes(conn, fecha, proyecto_id)
    vv.pop('horas_mes')
    return calcular_cargas(salario_mensual, fondos_reserva=fondos_reserva,
                           vacaciones=vacaciones, secap_iece=secap_iece, **vv)


def salario_categoria(conn, factor_sbu: float | None = None, fijo: float | None = None,
                      fecha=None, proyecto_id=None) -> float:
    """Salario mensual de una categoría: el fijo que puso el usuario o, si no,
    SBU × factor. Al cambiar el SBU, las que dependen de él se recalculan."""
    if fijo:
        return float(fijo)
    if factor_sbu is None:
        raise ValueError("La categoría necesita un salario fijo o un factor sobre el SBU.")
    return round(valor(conn, 'sbu', fecha, proyecto_id) * float(factor_sbu), 4)


def costo_hora(conn, salario_mensual: float, fecha=None, proyecto_id=None, **opciones) -> dict:
    """Costo por hora de un trabajador: (salario + cargas) / horas pagadas."""
    c = cargas_sociales(conn, salario_mensual, fecha, proyecto_id, **opciones)
    horas = valor(conn, 'horas_mes', fecha, proyecto_id)
    c['horas_mes'] = horas
    c['costo_hora'] = round(c['costo_mensual'] / horas, 4)
    return c


def resumen(conn, fecha=None, proyecto_id=None) -> list[dict]:
    """Para el panel: cada parámetro con su valor vigente, fuente y estado."""
    out = []
    for clave, (etq, unidad) in CLAVES.items():
        v = valor(conn, clave, fecha, proyecto_id)
        propio = proyecto_id is not None and conn.execute(
            "SELECT 1 FROM normativa_proyecto WHERE proyecto_id=? AND clave=?",
            (proyecto_id, clave)).fetchone() is not None
        h = conn.execute(
            "SELECT vigente_desde, fuente, estado, nota FROM normativa_parametros "
            "WHERE clave=? AND vigente_desde<=? ORDER BY vigente_desde DESC LIMIT 1",
            (clave, _fecha(fecha))).fetchone()
        out.append({'clave': clave, 'etiqueta': etq, 'unidad': unidad, 'valor': v,
                    'del_proyecto': propio,
                    'vigente_desde': h['vigente_desde'] if h else '',
                    'fuente': 'Valor del proyecto' if propio else (h['fuente'] if h else ''),
                    'estado': USUARIO if propio else (h['estado'] if h else ''),
                    'nota': h['nota'] if h else ''})
    return out


# ── Catálogo de salarios de la construcción (vacío hasta que el usuario lo cargue) ──

_COLS_SALARIOS = ('codigo', 'nombre', 'estructura', 'factor_sbu', 'salario_fijo',
                  'vigente_desde', 'fuente')


def importar_salarios_csv(conn, texto: str, *, estado: str = USUARIO) -> int:
    """Carga el catálogo desde CSV (coma o punto y coma), con encabezado:

        codigo, nombre, estructura, factor_sbu, salario_fijo, vigente_desde, fuente

    Cada fila lleva `factor_sbu` (salario = SBU × factor) o `salario_fijo`
    (USD/mes). Todo o nada: si una fila no es válida no se importa ninguna.
    Devuelve cuántas filas se guardaron."""
    import csv
    import io
    texto = texto.lstrip('\ufeff')
    muestra = texto.splitlines()[0] if texto.strip() else ''
    delim = ';' if muestra.count(';') > muestra.count(',') else ','
    lector = csv.DictReader(io.StringIO(texto), delimiter=delim)
    cols = [(c or '').strip().lower() for c in (lector.fieldnames or [])]
    faltan = [c for c in ('codigo', 'nombre', 'vigente_desde') if c not in cols]
    if faltan or not ({'factor_sbu', 'salario_fijo'} & set(cols)):
        raise ValueError("El archivo necesita las columnas codigo, nombre, vigente_desde y "
                         "factor_sbu o salario_fijo.")
    filas = []
    for n, crudo in enumerate(lector, start=2):
        r = {(k or '').strip().lower(): (v or '').strip() for k, v in crudo.items()}
        if not any(r.values()):
            continue

        def num(campo):
            t = r.get(campo, '').replace(',', '.')
            if not t:
                return None
            try:
                x = float(t)
            except ValueError:
                raise ValueError(f"Fila {n}: «{campo}» no es un número.")
            if x <= 0:
                raise ValueError(f"Fila {n}: «{campo}» debe ser mayor que cero.")
            return x
        factor, fijo = num('factor_sbu'), num('salario_fijo')
        if factor is None and fijo is None:
            raise ValueError(f"Fila {n}: falta factor_sbu o salario_fijo.")
        if not r.get('codigo') or not r.get('nombre'):
            raise ValueError(f"Fila {n}: falta el código o el nombre.")
        desde = r.get('vigente_desde', '')
        try:
            date.fromisoformat(desde)
        except ValueError:
            raise ValueError(f"Fila {n}: «vigente_desde» debe ser AAAA-MM-DD.")
        filas.append((r['codigo'], desde, r['nombre'], r.get('estructura', ''),
                      factor, fijo, r.get('fuente', ''), estado))
    if not filas:
        raise ValueError("El archivo no tiene filas.")
    conn.executemany(
        "INSERT INTO normativa_salarios (codigo, vigente_desde, nombre, estructura, "
        "factor_sbu, salario_fijo, fuente, estado) VALUES (?,?,?,?,?,?,?,?) "
        "ON CONFLICT(codigo, vigente_desde) DO UPDATE SET nombre=excluded.nombre, "
        "estructura=excluded.estructura, factor_sbu=excluded.factor_sbu, "
        "salario_fijo=excluded.salario_fijo, fuente=excluded.fuente, estado=excluded.estado",
        filas)
    conn.commit()
    return len(filas)


def salarios_vigentes(conn, fecha=None) -> list[dict]:
    """Para cada código, la fila más reciente con vigencia ≤ fecha."""
    return [dict(r) for r in conn.execute(
        "SELECT s.* FROM normativa_salarios s WHERE s.vigente_desde = ("
        " SELECT MAX(vigente_desde) FROM normativa_salarios t "
        " WHERE t.codigo=s.codigo AND t.vigente_desde<=?) ORDER BY s.estructura, s.codigo",
        (_fecha(fecha),))]


def salario_del_catalogo(conn, codigo: str, fecha=None, proyecto_id=None) -> dict:
    """{'nombre', 'factor_sbu', 'salario'} de un código del catálogo a una fecha;
    el salario sale de SBU × factor o del monto fijo."""
    r = next((x for x in salarios_vigentes(conn, fecha) if x['codigo'] == codigo), None)
    if r is None:
        raise LookupError(f"El código «{codigo}» no está en el catálogo de salarios.")
    sal = salario_categoria(conn, r['factor_sbu'], r['salario_fijo'], fecha, proyecto_id)
    return {'nombre': r['nombre'], 'factor_sbu': r['factor_sbu'], 'salario': sal,
            'fuente': r['fuente']}
