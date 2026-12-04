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
}

# Claves que el usuario puede fijar por proyecto.
CLAVES_POR_PROYECTO = ('sbu', 'iva', 'iess_patronal', 'secap', 'iece',
                       'fondos_reserva', 'vacaciones_dias', 'horas_mes')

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
    S = float(salario_mensual)
    if S <= 0:
        raise ValueError("El salario debe ser mayor que cero.")
    v = lambda k: valor(conn, k, fecha, proyecto_id)          # noqa: E731
    sbu = v('sbu')
    conceptos = [
        ('Décimo tercero', S * v('decimo_tercero') / 100),
        ('Décimo cuarto', sbu / 12),
        ('Aporte patronal IESS', S * v('iess_patronal') / 100),
    ]
    if fondos_reserva:
        conceptos.append(('Fondos de reserva', S * v('fondos_reserva') / 100))
    if vacaciones:
        conceptos.append(('Vacaciones', S * v('vacaciones_dias') / 360))
    if secap_iece:
        conceptos.append(('SECAP', S * v('secap') / 100))
        conceptos.append(('IECE', S * v('iece') / 100))
    filas = [(n, round(u, 4), round(u / S * 100, 4)) for n, u in conceptos]
    total = sum(u for _, u in conceptos)
    return {'conceptos': filas, 'total_usd': round(total, 4),
            'total_pct': round(total / S * 100, 4), 'costo_mensual': round(S + total, 4)}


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
