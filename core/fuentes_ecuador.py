# SPDX-License-Identifier: GPL-3.0-or-later
"""Registro trazable de fuentes ecuatorianas e índices IPCO.

Los índices IPCO son indicadores, no precios unitarios. Se almacenan en tablas
separadas de precios_referencia para impedir que se usen como cotizaciones.
"""
from __future__ import annotations

import csv
import math
from datetime import date
from pathlib import Path

FUENTES_ECUADOR = (
    {
        "nombre": "INEC - Índice de Precios de la Construcción (IPCO)",
        "tipo": "estadistica_oficial",
        "institucion": "Instituto Nacional de Estadística y Censos",
        "url": "https://www.ecuadorencifras.gob.ec/indice-de-precios-de-la-construccion/",
        "condiciones_uso": "Publicación estadística oficial. Citar fuente, período, nivel geográfico y estado del dato.",
        "ambito_geografico": "Ecuador",
        "observaciones": "Índices mensuales de productor/importador para materiales, equipo y maquinaria. No son precios unitarios ni cubren todos los recursos.",
    },
    {
        "nombre": "SERCOP - Contrataciones Abiertas Ecuador (OCDS)",
        "tipo": "contratacion_publica_datos_abiertos",
        "institucion": "Servicio Nacional de Contratación Pública",
        "url": "https://datosabiertos.compraspublicas.gob.ec/PLATAFORMA/datos-abiertos",
        "condiciones_uso": "Datos abiertos OCDS bajo CC BY 3.0 EC; atribuir, enlazar licencia e indicar transformaciones.",
        "ambito_geografico": "Ecuador",
        "observaciones": "Adjudicaciones históricas: comparar especificación, unidad, provincia, cantidad, fecha, IVA y alcance antes de usarlas como referencia.",
    },
    {
        "nombre": "CAMICON - Rubros referenciales",
        "tipo": "gremial_referencial",
        "institucion": "Cámara de la Industria de la Construcción",
        "url": "https://camicon.ec/web/download/rubros-referenciales-julio-septiembre-2026/",
        "condiciones_uso": "Consultar publicación y licencia/condiciones de distribución. No redistribuir bases comerciales o de suscripción sin autorización.",
        "ambito_geografico": "Ecuador",
        "observaciones": "Referencia técnica y comercial; registrar edición, fecha, ciudad, especificación y unidad. Verificar vigencia.",
    },
    {
        "nombre": "CAMICON - Salarios mínimos sectoriales 2026",
        "tipo": "gremial_referencial",
        "institucion": "Cámara de la Industria de la Construcción",
        "url": "https://camicon.ec/web/download/salarios-minimos-sectoriales-camicon-2026/",
        "condiciones_uso": "Consultar publicación y licencia/condiciones de distribución. Validar acuerdo ministerial y vigencia antes de aplicar.",
        "ambito_geografico": "Ecuador",
        "observaciones": "Referencia de categorías ocupacionales; no reemplaza la validación legal de jornada, aportes y beneficios.",
    },
    {
        "nombre": "Cámara de la Construcción de Guayaquil",
        "tipo": "gremial_local",
        "institucion": "Cámara de la Construcción de Guayaquil",
        "url": "",
        "condiciones_uso": "Registrar únicamente publicaciones o cotizaciones obtenidas legítimamente; verificar condiciones de uso.",
        "ambito_geografico": "Guayaquil, Guayas",
        "observaciones": "Referencia local para contraste de precios, mano de obra y costos; no se precargan precios no verificados.",
    },
    {
        "nombre": "Cámara de la Construcción de Quito",
        "tipo": "gremial_local",
        "institucion": "Cámara de la Construcción de Quito",
        "url": "",
        "condiciones_uso": "Registrar únicamente publicaciones o cotizaciones obtenidas legítimamente; verificar condiciones de uso.",
        "ambito_geografico": "Quito, Pichincha",
        "observaciones": "Referencia local para contraste de precios, mano de obra y costos; no se precargan precios no verificados.",
    },
)

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS indices_ipco (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    codigo_serie TEXT NOT NULL,
    denominacion TEXT NOT NULL,
    periodo TEXT NOT NULL,
    nivel_geografico TEXT NOT NULL DEFAULT 'NAC.',
    indice REAL NOT NULL CHECK(indice >= 0),
    estado_dato TEXT NOT NULL DEFAULT 'publicado',
    fuente_id INTEGER REFERENCES fuentes_precios(id) ON DELETE SET NULL,
    documento_ref TEXT DEFAULT '',
    pagina_ref TEXT DEFAULT '',
    notas TEXT DEFAULT '',
    importado_en TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(codigo_serie, periodo, nivel_geografico)
);
CREATE INDEX IF NOT EXISTS idx_ipco_periodo ON indices_ipco(periodo);
CREATE INDEX IF NOT EXISTS idx_ipco_serie ON indices_ipco(codigo_serie, nivel_geografico, periodo);
"""

def migrar_fuentes_ecuador(conn) -> dict[str, int]:
    from core.fuentes_precios import guardar_fuente
    conn.executescript(SCHEMA_SQL)
    for fuente in FUENTES_ECUADOR:
        guardar_fuente(conn, **fuente)
    return {
        "fuentes_ecuador": conn.execute(
            "SELECT COUNT(*) FROM fuentes_precios WHERE institucion IN "
            "('Instituto Nacional de Estadística y Censos', "
            "'Servicio Nacional de Contratación Pública', "
            "'Cámara de la Industria de la Construcción', "
            "'Cámara de la Construcción de Guayaquil', "
            "'Cámara de la Construcción de Quito')"
        ).fetchone()[0],
        "indices_ipco": conn.execute("SELECT COUNT(*) FROM indices_ipco").fetchone()[0],
    }


def importar_indices_ipco(conn, filas, *, fuente_id=None, documento_ref="",
                           estado_dato="publicado") -> int:
    """Importa índices ya extraídos de un archivo oficial; no acepta precios."""
    normalizadas = []
    vistos = set()
    for fila in filas:
        codigo = str(fila.get("codigo_serie") or fila.get("codigo") or "").strip()
        nombre = str(fila.get("denominacion") or fila.get("serie") or "").strip()
        periodo = str(fila.get("periodo") or "").strip()[:7]
        nivel = str(fila.get("nivel_geografico") or fila.get("nivel") or "NAC.").strip()
        valor = fila.get("indice")
        if not codigo or not nombre or len(periodo) != 7:
            raise ValueError("Cada índice requiere código, denominación y período AAAA-MM.")
        try:
            date.fromisoformat(periodo + "-01")
            numero = float(str(valor).replace(",", "."))
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Índice IPCO no válido para la serie {codigo}.") from exc
        if not math.isfinite(numero) or numero < 0:
            raise ValueError(f"Índice IPCO negativo o no finito para {codigo}.")
        if estado_dato not in {"publicado", "provisional", "rectificado", "por_verificar"}:
            raise ValueError("Estado del dato IPCO no reconocido.")
        clave = (codigo, periodo, nivel)
        if clave in vistos:
            raise ValueError(f"Serie/período/nivel duplicado: {clave}.")
        vistos.add(clave)
        normalizadas.append((codigo, nombre, periodo, nivel, numero, estado_dato,
                             fuente_id, documento_ref, str(fila.get("pagina_ref") or ""),
                             str(fila.get("notas") or "")))
    if not normalizadas:
        return 0
    if fuente_id is not None and not conn.execute(
            "SELECT 1 FROM fuentes_precios WHERE id=?", (fuente_id,)).fetchone():
        raise ValueError("La fuente IPCO seleccionada no existe.")
    with conn:
        conn.executemany(
            """INSERT INTO indices_ipco
               (codigo_serie,denominacion,periodo,nivel_geografico,indice,estado_dato,
                fuente_id,documento_ref,pagina_ref,notas)
               VALUES(?,?,?,?,?,?,?,?,?,?)
               ON CONFLICT(codigo_serie,periodo,nivel_geografico) DO UPDATE SET
                 denominacion=excluded.denominacion, indice=excluded.indice,
                 estado_dato=excluded.estado_dato, fuente_id=excluded.fuente_id,
                 documento_ref=excluded.documento_ref, pagina_ref=excluded.pagina_ref,
                 notas=excluded.notas, importado_en=CURRENT_TIMESTAMP""",
            normalizadas)
    return len(normalizadas)


def leer_indices_ipco_csv(ruta: str) -> list[dict]:
    """Lee CSV UTF-8 (coma o punto y coma) con columnas IPCO documentadas."""
    path = Path(ruta)
    if path.suffix.lower() != ".csv":
        raise ValueError("Use CSV exportado desde la hoja oficial IPCO.")
    raw = path.read_text(encoding="utf-8-sig")
    try:
        dialect = csv.Sniffer().sniff(raw[:4096], delimiters=";,\t")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(raw.splitlines(), dialect=dialect)
    if not reader.fieldnames:
        raise ValueError("El CSV IPCO no tiene encabezados.")
    aliases = {h.strip().casefold(): h for h in reader.fieldnames if h}
    required = {"codigo_serie", "denominacion", "periodo", "indice"}
    if not required.issubset(aliases):
        raise ValueError("Columnas requeridas: codigo_serie, denominacion, periodo, indice.")
    return [{
        "codigo_serie": row.get(aliases["codigo_serie"]),
        "denominacion": row.get(aliases["denominacion"]),
        "periodo": row.get(aliases["periodo"]),
        "nivel_geografico": row.get(aliases.get("nivel_geografico", ""), "NAC."),
        "indice": row.get(aliases["indice"]),
        "pagina_ref": row.get(aliases.get("pagina_ref", ""), ""),
        "notas": row.get(aliases.get("notas", ""), ""),
    } for row in reader]
