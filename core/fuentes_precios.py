# SPDX-License-Identifier: GPL-3.0-or-later
"""Fuentes y precios de referencia trazables para Presupuesto Ec.

No sustituye el precio activo del catálogo: las observaciones se conservan
separadas hasta que el usuario decida aplicar una de ellas.
"""
from __future__ import annotations

from datetime import date


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS fuentes_precios (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre TEXT NOT NULL,
    tipo TEXT NOT NULL DEFAULT 'otro',
    institucion TEXT DEFAULT '',
    url TEXT DEFAULT '',
    condiciones_uso TEXT DEFAULT '',
    ambito_geografico TEXT DEFAULT '',
    observaciones TEXT DEFAULT '',
    activo INTEGER NOT NULL DEFAULT 1,
    creado_en TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(nombre, tipo, ambito_geografico)
);
CREATE TABLE IF NOT EXISTS precios_referencia (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    recurso_id INTEGER REFERENCES recursos(id) ON DELETE SET NULL,
    fuente_id INTEGER REFERENCES fuentes_precios(id) ON DELETE SET NULL,
    codigo_recurso TEXT DEFAULT '',
    descripcion_recurso TEXT DEFAULT '',
    unidad TEXT DEFAULT '',
    precio REAL NOT NULL CHECK(precio >= 0),
    moneda TEXT NOT NULL DEFAULT 'USD',
    ciudad TEXT DEFAULT '',
    provincia TEXT DEFAULT '',
    fecha_publicacion TEXT DEFAULT '',
    fecha_consulta TEXT NOT NULL,
    vigencia_desde TEXT DEFAULT '',
    vigencia_hasta TEXT DEFAULT '',
    iva_incluido INTEGER,
    descuento_pct REAL,
    especificacion TEXT DEFAULT '',
    marca_modelo TEXT DEFAULT '',
    proveedor TEXT DEFAULT '',
    tipo_precio TEXT NOT NULL DEFAULT 'referencial',
    estado_validacion TEXT NOT NULL DEFAULT 'pendiente',
    documento_ref TEXT DEFAULT '',
    pagina_ref TEXT DEFAULT '',
    notas TEXT DEFAULT '',
    creado_en TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_precios_ref_recurso
    ON precios_referencia(recurso_id, fecha_consulta DESC);
CREATE INDEX IF NOT EXISTS idx_precios_ref_geo
    ON precios_referencia(provincia, ciudad, fecha_consulta DESC);
CREATE INDEX IF NOT EXISTS idx_precios_ref_fuente
    ON precios_referencia(fuente_id, fecha_consulta DESC);
"""


def migrar_fuentes_precios(conn) -> dict[str, int]:
    """Crea el registro de fuentes y observaciones; puede ejecutarse varias veces."""
    conn.executescript(SCHEMA_SQL)
    return {
        "fuentes": conn.execute("SELECT COUNT(*) FROM fuentes_precios").fetchone()[0],
        "referencias": conn.execute("SELECT COUNT(*) FROM precios_referencia").fetchone()[0],
    }


def _texto(valor, campo: str, *, obligatorio: bool = False) -> str:
    resultado = str(valor or "").strip()
    if obligatorio and not resultado:
        raise ValueError(f"{campo} es obligatorio.")
    return resultado


def _fecha(valor, campo: str, *, obligatoria: bool = False) -> str:
    texto = _texto(valor, campo)
    if not texto:
        if obligatoria:
            raise ValueError(f"{campo} es obligatoria (AAAA-MM-DD).")
        return ""
    try:
        return date.fromisoformat(texto).isoformat()
    except ValueError as exc:
        raise ValueError(f"{campo} debe tener formato AAAA-MM-DD.") from exc


def guardar_fuente(conn, *, nombre: str, tipo: str = "otro",
                   institucion: str = "", url: str = "",
                   condiciones_uso: str = "", ambito_geografico: str = "",
                   observaciones: str = "", activo: bool = True) -> int:
    """Crea o actualiza una fuente identificada por nombre, tipo y ámbito."""
    nombre = _texto(nombre, "El nombre de la fuente", obligatorio=True)
    tipo = _texto(tipo, "El tipo de fuente") or "otro"
    ambito = _texto(ambito_geografico, "El ámbito geográfico")
    conn.execute(
        """INSERT INTO fuentes_precios
           (nombre,tipo,institucion,url,condiciones_uso,ambito_geografico,observaciones,activo)
           VALUES (?,?,?,?,?,?,?,?)
           ON CONFLICT(nombre,tipo,ambito_geografico) DO UPDATE SET
             institucion=excluded.institucion, url=excluded.url,
             condiciones_uso=excluded.condiciones_uso,
             observaciones=excluded.observaciones, activo=excluded.activo""",
        (nombre, tipo, _texto(institucion, "Institución"),
         _texto(url, "URL"), _texto(condiciones_uso, "Condiciones de uso"),
         ambito, _texto(observaciones, "Observaciones"), int(bool(activo)))
    )
    row = conn.execute(
        "SELECT id FROM fuentes_precios WHERE nombre=? AND tipo=? AND ambito_geografico=?",
        (nombre, tipo, ambito)
    ).fetchone()
    return int(row[0])


def registrar_referencia(conn, *, precio: float, fecha_consulta: str | None = None,
                         recurso_id: int | None = None, fuente_id: int | None = None,
                         codigo_recurso: str = "", descripcion_recurso: str = "",
                         unidad: str = "", moneda: str = "USD", ciudad: str = "",
                         provincia: str = "", fecha_publicacion: str = "",
                         vigencia_desde: str = "", vigencia_hasta: str = "",
                         iva_incluido: bool | None = None, descuento_pct: float | None = None,
                         especificacion: str = "", marca_modelo: str = "",
                         proveedor: str = "", tipo_precio: str = "referencial",
                         estado_validacion: str = "pendiente", documento_ref: str = "",
                         pagina_ref: str = "", notas: str = "") -> int:
    """Guarda una observación externa sin tocar el precio activo del recurso."""
    try:
        precio = float(precio)
    except (TypeError, ValueError) as exc:
        raise ValueError("El precio debe ser numérico.") from exc
    if precio < 0:
        raise ValueError("El precio no puede ser negativo.")
    if recurso_id is not None:
        recurso = conn.execute(
            "SELECT codigo,descripcion,unidad FROM recursos WHERE id=?", (recurso_id,)
        ).fetchone()
        if not recurso:
            raise ValueError("El recurso seleccionado no existe.")
        codigo_recurso = codigo_recurso or recurso["codigo"] or ""
        descripcion_recurso = descripcion_recurso or recurso["descripcion"] or ""
        unidad = unidad or recurso["unidad"] or ""
    if fuente_id is not None and not conn.execute(
            "SELECT 1 FROM fuentes_precios WHERE id=?", (fuente_id,)).fetchone():
        raise ValueError("La fuente seleccionada no existe.")
    consulta = _fecha(fecha_consulta or date.today().isoformat(),
                      "La fecha de consulta", obligatoria=True)
    publicacion = _fecha(fecha_publicacion, "La fecha de publicación")
    desde = _fecha(vigencia_desde, "La vigencia desde")
    hasta = _fecha(vigencia_hasta, "La vigencia hasta")
    if desde and hasta and hasta < desde:
        raise ValueError("La fecha final de vigencia no puede ser anterior a la inicial.")
    if descuento_pct is not None and not 0 <= float(descuento_pct) <= 100:
        raise ValueError("El descuento debe estar entre 0 y 100 %.")
    if iva_incluido not in (None, True, False):
        raise ValueError("iva_incluido debe ser verdadero, falso o desconocido.")
    cur = conn.execute(
        """INSERT INTO precios_referencia (
           recurso_id,fuente_id,codigo_recurso,descripcion_recurso,unidad,precio,moneda,
           ciudad,provincia,fecha_publicacion,fecha_consulta,vigencia_desde,vigencia_hasta,
           iva_incluido,descuento_pct,especificacion,marca_modelo,proveedor,tipo_precio,
           estado_validacion,documento_ref,pagina_ref,notas)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (recurso_id, fuente_id, _texto(codigo_recurso, "Código"),
         _texto(descripcion_recurso, "Descripción"), _texto(unidad, "Unidad"),
         precio, _texto(moneda, "Moneda") or "USD", _texto(ciudad, "Ciudad"),
         _texto(provincia, "Provincia"), publicacion, consulta, desde, hasta,
         None if iva_incluido is None else int(iva_incluido),
         None if descuento_pct is None else float(descuento_pct),
         _texto(especificacion, "Especificación"), _texto(marca_modelo, "Marca/modelo"),
         _texto(proveedor, "Proveedor"), _texto(tipo_precio, "Tipo de precio") or "referencial",
         _texto(estado_validacion, "Estado") or "pendiente",
         _texto(documento_ref, "Documento"), _texto(pagina_ref, "Página"),
         _texto(notas, "Notas"))
    )
    return int(cur.lastrowid)


def listar_referencias(conn, *, recurso_id: int | None = None,
                       provincia: str = "", ciudad: str = "",
                       fecha_corte: str = "", solo_validadas: bool = False,
                       limite: int = 500) -> list:
    """Consulta referencias sin promoverlas al catálogo."""
    sql = """SELECT p.*, f.nombre AS fuente_nombre, f.tipo AS fuente_tipo
             FROM precios_referencia p
             LEFT JOIN fuentes_precios f ON f.id=p.fuente_id WHERE 1=1"""
    args: list = []
    if recurso_id is not None:
        sql += " AND p.recurso_id=?"
        args.append(recurso_id)
    if provincia.strip():
        sql += " AND lower(p.provincia)=lower(?)"
        args.append(provincia.strip())
    if ciudad.strip():
        sql += " AND lower(p.ciudad)=lower(?)"
        args.append(ciudad.strip())
    if fecha_corte:
        corte = _fecha(fecha_corte, "La fecha de corte", obligatoria=True)
        sql += " AND p.fecha_consulta<=?"
        args.append(corte)
        sql += " AND (p.vigencia_desde='' OR p.vigencia_desde<=?)"
        args.append(corte)
        sql += " AND (p.vigencia_hasta='' OR p.vigencia_hasta>=?)"
        args.append(corte)
    if solo_validadas:
        sql += " AND p.estado_validacion='validado'"
    sql += " ORDER BY p.fecha_consulta DESC, p.id DESC LIMIT ?"
    args.append(max(1, min(int(limite), 5000)))
    return conn.execute(sql, args).fetchall()


def comparar_referencias(conn, recurso_id: int, *, fecha_corte: str = "",
                          solo_validadas: bool = False) -> list:
    """Compara solo observaciones del mismo recurso y unidad exacta."""
    recurso = conn.execute(
        "SELECT unidad FROM recursos WHERE id=?", (recurso_id,)
    ).fetchone()
    if not recurso:
        raise ValueError("El recurso seleccionado no existe.")
    unidad = (recurso["unidad"] or "").strip().casefold()
    filas = listar_referencias(conn, recurso_id=recurso_id,
                               fecha_corte=fecha_corte,
                               solo_validadas=solo_validadas)
    return [r for r in filas
            if (r["unidad"] or "").strip().casefold() == unidad
            and (r["moneda"] or "USD").upper() == "USD"]


def aplicar_referencia(conn, referencia_id: int, *, origen: str = "Referencia aplicada por usuario") -> None:
    """Aplica una observación explícitamente seleccionada y registra el cambio."""
    ref = conn.execute(
        """SELECT p.*, f.nombre AS fuente_nombre FROM precios_referencia p
           LEFT JOIN fuentes_precios f ON f.id=p.fuente_id WHERE p.id=?""",
        (referencia_id,)
    ).fetchone()
    if not ref or ref["recurso_id"] is None:
        raise ValueError("La referencia no está vinculada a un recurso del catálogo.")
    if ref["estado_validacion"] != "validado":
        raise ValueError("Valide la fuente y el dato antes de aplicar esta referencia.")
    recurso = conn.execute(
        "SELECT codigo,descripcion,unidad,precio FROM recursos WHERE id=?",
        (ref["recurso_id"],)
    ).fetchone()
    if not recurso:
        raise ValueError("El recurso vinculado ya no existe.")
    if (recurso["unidad"] or "").strip().casefold() != (ref["unidad"] or "").strip().casefold():
        raise ValueError("La unidad de la referencia no coincide con la unidad del catálogo.")
    if (ref["moneda"] or "USD").upper() != "USD":
        raise ValueError("Convierta la moneda y registre el tipo de cambio antes de aplicar.")
    fecha = ref["fecha_publicacion"] or ref["fecha_consulta"]
    fuente = ref["fuente_nombre"] or ref["tipo_precio"] or "Referencia externa"
    anterior = float(recurso["precio"] or 0)
    conn.execute(
        """UPDATE recursos SET precio=?, proveedor=?, fuente_precio=?, fecha_precio=?
           WHERE id=?""",
        (float(ref["precio"]), ref["proveedor"] or "", fuente, fecha, ref["recurso_id"])
    )
    from core.precios_historial import registrar_precio
    registrar_precio(conn, int(ref["recurso_id"]), precio=float(ref["precio"]),
                     fuente=fuente, fecha=fecha, origen=origen,
                     precio_anterior=anterior,
                     observacion=f"Referencia #{referencia_id}; ciudad={ref['ciudad'] or '—'}, "
                                 f"provincia={ref['provincia'] or '—'}; "
                                 f"documento={ref['documento_ref'] or '—'}")
