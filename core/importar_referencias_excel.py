# SPDX-License-Identifier: GPL-3.0-or-later
"""Importación trazable de precios y APU referenciales desde una plantilla Excel.

Los datos importados se guardan como referencias externas. Nunca se insertan
automáticamente en el catálogo activo ni en la biblioteca de APU de producción.
"""
from __future__ import annotations

import math
import re
import unicodedata
from datetime import date, datetime
from pathlib import Path

TIPOS_RECURSO = {"MAT", "MO", "EQ", "SC"}
HOJAS = {
    "PRECIOS": [
        "Fuente", "Tipo_fuente", "Institucion", "URL", "Ambito_geografico",
        "Codigo_recurso", "Tipo_recurso", "Descripcion", "Unidad", "Precio",
        "Moneda", "Ciudad", "Provincia", "Fecha_publicacion", "Fecha_consulta",
        "Vigencia_desde", "Vigencia_hasta", "IVA_incluido", "Descuento_pct",
        "Especificacion", "Marca_modelo", "Proveedor", "Tipo_precio",
        "Estado_validacion", "Documento_ref", "Pagina_ref", "Notas",
    ],
    "APU": [
        "Codigo_APU", "Descripcion", "Unidad", "Rendimiento", "Fuente",
        "Tipo_fuente", "Institucion", "URL", "Ambito_geografico", "Ciudad",
        "Provincia", "Fecha_publicacion", "Fecha_consulta", "Vigencia_desde",
        "Vigencia_hasta", "Estado_validacion", "Documento_ref", "Pagina_ref",
        "Notas",
    ],
    "APU_DETALLE": [
        "Codigo_APU", "Tipo_recurso", "Codigo_recurso", "Descripcion_recurso",
        "Unidad", "Cantidad", "Cuadrilla", "Precio_referencial", "Observaciones",
    ],
}


def migrar_referencias_apu(conn) -> None:
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS apus_referencia (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        codigo TEXT DEFAULT '',
        descripcion TEXT NOT NULL,
        unidad TEXT DEFAULT '',
        rendimiento REAL,
        fuente_id INTEGER REFERENCES fuentes_precios(id) ON DELETE SET NULL,
        ciudad TEXT DEFAULT '',
        provincia TEXT DEFAULT '',
        fecha_publicacion TEXT DEFAULT '',
        fecha_consulta TEXT NOT NULL,
        vigencia_desde TEXT DEFAULT '',
        vigencia_hasta TEXT DEFAULT '',
        estado_validacion TEXT NOT NULL DEFAULT 'pendiente',
        documento_ref TEXT DEFAULT '',
        pagina_ref TEXT DEFAULT '',
        notas TEXT DEFAULT '',
        creado_en TEXT DEFAULT CURRENT_TIMESTAMP
    );
    CREATE INDEX IF NOT EXISTS idx_apus_ref_codigo ON apus_referencia(codigo);
    CREATE INDEX IF NOT EXISTS idx_apus_ref_geo ON apus_referencia(provincia, ciudad);
    CREATE TABLE IF NOT EXISTS apus_referencia_detalle (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        apu_referencia_id INTEGER NOT NULL REFERENCES apus_referencia(id) ON DELETE CASCADE,
        recurso_id INTEGER REFERENCES recursos(id) ON DELETE SET NULL,
        tipo_recurso TEXT DEFAULT '',
        codigo_recurso TEXT DEFAULT '',
        descripcion_recurso TEXT NOT NULL,
        unidad TEXT DEFAULT '',
        cantidad REAL NOT NULL DEFAULT 0,
        cuadrilla REAL,
        precio_referencial REAL,
        observaciones TEXT DEFAULT ''
    );
    CREATE INDEX IF NOT EXISTS idx_apu_ref_detalle ON apus_referencia_detalle(apu_referencia_id);
    """)


def _norm(v) -> str:
    s = unicodedata.normalize("NFKD", str(v or "").strip())
    return "".join(c for c in s if not unicodedata.combining(c)).casefold().replace(" ", "_")


def _text(v) -> str:
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    if isinstance(v, (date, datetime)):
        return v.date().isoformat() if isinstance(v, datetime) else v.isoformat()
    return str(v).strip()


def _number(v, field: str, *, required: bool = False, nonnegative: bool = True):
    if v is None or str(v).strip() == "":
        if required:
            raise ValueError(f"{field}: dato obligatorio.")
        return None
    if isinstance(v, str):
        v = v.strip().replace(" ", "")
        if "," in v and "." in v:
            # Formato local 1.234,56; si la coma aparece después del punto.
            v = v.replace(".", "").replace(",", ".") if v.rfind(",") > v.rfind(".") else v.replace(",", "")
        else:
            v = v.replace(",", ".")
    try:
        n = float(v)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field}: debe ser numérico.") from exc
    if not math.isfinite(n) or (nonnegative and n < 0):
        raise ValueError(f"{field}: valor no válido.")
    return n


def _date(v, field: str, *, required: bool = False) -> str:
    s = _text(v)
    if not s:
        if required:
            raise ValueError(f"{field}: fecha obligatoria (AAAA-MM-DD).")
        return ""
    try:
        if isinstance(v, (date, datetime)):
            return _text(v)
        return date.fromisoformat(s[:10]).isoformat()
    except ValueError as exc:
        raise ValueError(f"{field}: use AAAA-MM-DD.") from exc


def _rows(ws):
    iterator = ws.iter_rows(values_only=True)
    headers = next(iterator, None)
    if not headers:
        return []
    names = [_norm(x) for x in headers]
    out = []
    for n, values in enumerate(iterator, start=2):
        row = {names[i]: (values[i] if i < len(values) else None)
               for i in range(len(names)) if names[i]}
        if any(_text(v) for v in row.values()):
            row["_fila"] = n
            out.append(row)
    return out


def analizar_excel(ruta: str) -> dict:
    """Lee la plantilla y valida filas sin escribir en la base de datos."""
    from openpyxl import load_workbook

    path = Path(ruta)
    if path.suffix.lower() not in {".xlsx", ".xlsm"}:
        raise ValueError("Use un archivo .xlsx o .xlsm para esta plantilla.")
    wb = load_workbook(path, read_only=True, data_only=True)
    try:
        faltan = [s for s in HOJAS if s not in wb.sheetnames]
        if faltan:
            raise ValueError("Faltan hojas de la plantilla: " + ", ".join(faltan))
        precios = _rows(wb["PRECIOS"])
        apus = _rows(wb["APU"])
        detalles = _rows(wb["APU_DETALLE"])
    finally:
        wb.close()

    errores = []
    avisos = []
    valid_precios, valid_apus, valid_detalles = [], [], []
    codigos_apu = set()

    for row in precios:
        f = row["_fila"]
        try:
            desc = _text(row.get("descripcion"))
            unidad = _text(row.get("unidad"))
            fuente = _text(row.get("fuente"))
            if not desc or not unidad or not fuente:
                raise ValueError("Fuente, descripción y unidad son obligatorias.")
            tipo = (_text(row.get("tipo_recurso")).upper() or "")
            if tipo and tipo not in TIPOS_RECURSO:
                raise ValueError("Tipo_recurso debe ser MAT, MO, EQ o SC.")
            precio = _number(row.get("precio"), "Precio", required=True)
            consulta = _date(row.get("fecha_consulta"), "Fecha_consulta", required=True)
            pub = _date(row.get("fecha_publicacion"), "Fecha_publicacion")
            desde = _date(row.get("vigencia_desde"), "Vigencia_desde")
            hasta = _date(row.get("vigencia_hasta"), "Vigencia_hasta")
            if desde and hasta and hasta < desde:
                raise ValueError("Vigencia_hasta es anterior a Vigencia_desde.")
            iva = _text(row.get("iva_incluido")).casefold()
            if iva not in {"", "si", "sí", "no", "true", "false", "1", "0"}:
                raise ValueError("IVA_incluido debe ser SI, NO o vacío.")
            estado = _text(row.get("estado_validacion")).casefold() or "pendiente"
            if estado not in {"pendiente", "validado"}:
                raise ValueError("Estado_validacion debe ser pendiente o validado.")
            valid_precios.append({
                "fila": f, "fuente": fuente, "tipo_fuente": _text(row.get("tipo_fuente")) or "otro",
                "institucion": _text(row.get("institucion")), "url": _text(row.get("url")),
                "ambito": _text(row.get("ambito_geografico")), "codigo": _text(row.get("codigo_recurso")),
                "tipo_recurso": tipo, "descripcion": desc, "unidad": unidad, "precio": precio,
                "moneda": _text(row.get("moneda")) or "USD", "ciudad": _text(row.get("ciudad")),
                "provincia": _text(row.get("provincia")), "publicacion": pub, "consulta": consulta,
                "desde": desde, "hasta": hasta,
                "iva": True if iva in {"si", "sí", "true", "1"} else False if iva in {"no", "false", "0"} else None,
                "descuento": _number(row.get("descuento_pct"), "Descuento_pct"),
                "especificacion": _text(row.get("especificacion")),
                "marca_modelo": _text(row.get("marca_modelo")), "proveedor": _text(row.get("proveedor")),
                "tipo_precio": _text(row.get("tipo_precio")) or "referencial", "estado": estado,
                "documento": _text(row.get("documento_ref")), "pagina": _text(row.get("pagina_ref")),
                "notas": _text(row.get("notas")),
            })
        except ValueError as exc:
            errores.append(f"PRECIOS fila {f}: {exc}")

    for row in apus:
        f = row["_fila"]
        try:
            codigo = _text(row.get("codigo_apu"))
            desc = _text(row.get("descripcion"))
            unidad = _text(row.get("unidad"))
            fuente = _text(row.get("fuente"))
            if not codigo or not desc or not unidad or not fuente:
                raise ValueError("Código, descripción, unidad y fuente son obligatorios.")
            if codigo in codigos_apu:
                raise ValueError(f"Código APU duplicado en la hoja: {codigo}.")
            codigos_apu.add(codigo)
            consulta = _date(row.get("fecha_consulta"), "Fecha_consulta", required=True)
            pub = _date(row.get("fecha_publicacion"), "Fecha_publicacion")
            desde = _date(row.get("vigencia_desde"), "Vigencia_desde")
            hasta = _date(row.get("vigencia_hasta"), "Vigencia_hasta")
            if desde and hasta and hasta < desde:
                raise ValueError("Vigencia_hasta es anterior a Vigencia_desde.")
            estado = _text(row.get("estado_validacion")).casefold() or "pendiente"
            if estado not in {"pendiente", "validado"}:
                raise ValueError("Estado_validacion debe ser pendiente o validado.")
            valid_apus.append({
                "fila": f, "codigo": codigo, "descripcion": desc, "unidad": unidad,
                "rendimiento": _number(row.get("rendimiento"), "Rendimiento"),
                "fuente": fuente, "tipo_fuente": _text(row.get("tipo_fuente")) or "otro",
                "institucion": _text(row.get("institucion")), "url": _text(row.get("url")),
                "ambito": _text(row.get("ambito_geografico")), "ciudad": _text(row.get("ciudad")),
                "provincia": _text(row.get("provincia")), "publicacion": pub, "consulta": consulta,
                "desde": desde, "hasta": hasta, "estado": estado,
                "documento": _text(row.get("documento_ref")), "pagina": _text(row.get("pagina_ref")),
                "notas": _text(row.get("notas")),
            })
        except ValueError as exc:
            errores.append(f"APU fila {f}: {exc}")

    for row in detalles:
        f = row["_fila"]
        try:
            codigo_apu = _text(row.get("codigo_apu"))
            tipo = _text(row.get("tipo_recurso")).upper()
            desc = _text(row.get("descripcion_recurso"))
            unidad = _text(row.get("unidad"))
            if not codigo_apu or not desc or not unidad:
                raise ValueError("Código_APU, Descripcion_recurso y Unidad son obligatorios.")
            if codigo_apu not in codigos_apu:
                raise ValueError(f"El APU {codigo_apu} no está definido en la hoja APU.")
            if tipo and tipo not in TIPOS_RECURSO:
                raise ValueError("Tipo_recurso debe ser MAT, MO, EQ o SC.")
            cantidad = _number(row.get("cantidad"), "Cantidad", required=True)
            valid_detalles.append({
                "fila": f, "codigo_apu": codigo_apu, "tipo": tipo,
                "codigo": _text(row.get("codigo_recurso")), "descripcion": desc,
                "unidad": unidad, "cantidad": cantidad,
                "cuadrilla": _number(row.get("cuadrilla"), "Cuadrilla"),
                "precio": _number(row.get("precio_referencial"), "Precio_referencial"),
                "observaciones": _text(row.get("observaciones")),
            })
        except ValueError as exc:
            errores.append(f"APU_DETALLE fila {f}: {exc}")

    if not valid_precios and not valid_apus:
        avisos.append("No hay filas válidas de precios ni encabezados APU.")
    return {"precios": valid_precios, "apus": valid_apus, "detalles": valid_detalles,
            "errores": errores, "avisos": avisos,
            "resumen": {"precios": len(valid_precios), "apus": len(valid_apus),
                        "detalles": len(valid_detalles), "errores": len(errores)}}


def importar_analisis(conn, analisis: dict) -> dict:
    """Guarda filas validadas en un único savepoint; no modifica catálogos activos."""
    from core.fuentes_precios import guardar_fuente, registrar_referencia

    migrar_referencias_apu(conn)
    conn.execute("SAVEPOINT importar_referencias_excel")
    try:
        fuentes_cache = {}
        def fuente_id(row):
            key = (row["fuente"], row["tipo_fuente"], row["ambito"])
            if key not in fuentes_cache:
                fuentes_cache[key] = guardar_fuente(
                    conn, nombre=row["fuente"], tipo=row["tipo_fuente"],
                    institucion=row["institucion"], url=row["url"],
                    ambito_geografico=row["ambito"],
                    observaciones="Importada desde Excel; revisar condiciones de uso.",
                )
            return fuentes_cache[key]

        def recurso_id(codigo, tipo):
            if not codigo:
                return None
            sql = "SELECT id FROM recursos WHERE codigo=?"
            args = [codigo]
            if tipo:
                sql += " AND tipo=?"
                args.append(tipo)
            encontrados = conn.execute(sql, args).fetchall()
            return int(encontrados[0][0]) if len(encontrados) == 1 else None

        for row in analisis["precios"]:
            fid = fuente_id(row)
            registrar_referencia(
                conn, recurso_id=recurso_id(row["codigo"], row["tipo_recurso"]),
                fuente_id=fid, codigo_recurso=row["codigo"],
                descripcion_recurso=row["descripcion"], unidad=row["unidad"],
                precio=row["precio"], moneda=row["moneda"], ciudad=row["ciudad"],
                provincia=row["provincia"], fecha_publicacion=row["publicacion"],
                fecha_consulta=row["consulta"], vigencia_desde=row["desde"],
                vigencia_hasta=row["hasta"], iva_incluido=row["iva"],
                descuento_pct=row["descuento"], especificacion=row["especificacion"],
                marca_modelo=row["marca_modelo"], proveedor=row["proveedor"],
                tipo_precio=row["tipo_precio"], estado_validacion=row["estado"],
                documento_ref=row["documento"], pagina_ref=row["pagina"], notas=row["notas"],
            )

        apu_ids = {}
        for row in analisis["apus"]:
            fid = fuente_id(row)
            cur = conn.execute(
                """INSERT INTO apus_referencia
                   (codigo,descripcion,unidad,rendimiento,fuente_id,ciudad,provincia,
                    fecha_publicacion,fecha_consulta,vigencia_desde,vigencia_hasta,
                    estado_validacion,documento_ref,pagina_ref,notas)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (row["codigo"], row["descripcion"], row["unidad"], row["rendimiento"],
                 fid, row["ciudad"], row["provincia"], row["publicacion"], row["consulta"],
                 row["desde"], row["hasta"], row["estado"], row["documento"],
                 row["pagina"], row["notas"]),
            )
            apu_ids[row["codigo"]] = int(cur.lastrowid)

        for row in analisis["detalles"]:
            conn.execute(
                """INSERT INTO apus_referencia_detalle
                   (apu_referencia_id,recurso_id,tipo_recurso,codigo_recurso,
                    descripcion_recurso,unidad,cantidad,cuadrilla,precio_referencial,observaciones)
                   VALUES (?,?,?,?,?,?,?,?,?,?)""",
                (apu_ids[row["codigo_apu"]], recurso_id(row["codigo"], row["tipo"]),
                 row["tipo"], row["codigo"], row["descripcion"], row["unidad"],
                 row["cantidad"], row["cuadrilla"], row["precio"], row["observaciones"]),
            )
        conn.execute("RELEASE SAVEPOINT importar_referencias_excel")
    except Exception:
        conn.execute("ROLLBACK TO SAVEPOINT importar_referencias_excel")
        conn.execute("RELEASE SAVEPOINT importar_referencias_excel")
        raise
    return {"precios": len(analisis["precios"]), "apus": len(analisis["apus"]),
            "detalles": len(analisis["detalles"]), "errores": len(analisis["errores"])}


def crear_plantilla_excel(ruta: str) -> str:
    """Crea una plantilla de tres hojas con encabezados y una fila de ejemplo comentada."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.worksheet.datavalidation import DataValidation

    wb = Workbook()
    ws = wb.active
    ws.title = "PRECIOS"
    for nombre, headers in HOJAS.items():
        hoja = ws if nombre == "PRECIOS" else wb.create_sheet(nombre)
        hoja.append(headers)
        for cell in hoja[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="42566B")
            cell.alignment = Alignment(wrap_text=True, vertical="center")
        hoja.freeze_panes = "A2"
        hoja.auto_filter.ref = hoja.dimensions
        for col in hoja.columns:
            letra = col[0].column_letter
            hoja.column_dimensions[letra].width = min(
                max(14, max(len(str(c.value or "")) for c in col) + 2), 32
            )
    # Validaciones orientativas: los valores no se fuerzan en la importación.
    dv_tipo = DataValidation(type="list", formula1='"MAT,MO,EQ,SC"', allow_blank=True)
    ws.add_data_validation(dv_tipo)
    dv_tipo.add("G2:G10000")
    dv_iva = DataValidation(type="list", formula1='"SI,NO"', allow_blank=True)
    ws.add_data_validation(dv_iva)
    dv_iva.add("R2:R10000")
    dv_estado = DataValidation(type="list", formula1='"pendiente,validado"', allow_blank=True)
    ws.add_data_validation(dv_estado)
    dv_estado.add("X2:X10000")
    wb.save(ruta)
    return ruta
