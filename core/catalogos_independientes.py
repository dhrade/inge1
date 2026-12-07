# SPDX-License-Identifier: GPL-3.0-or-later
"""Catálogos ecuatorianos independientes, con compatibilidad APU heredada.

`recursos` conserva los IDs usados por APU y presupuestos. Cada familia tiene
una tabla propia y campos ampliables. Los triggers sincronizan solo los campos
comunes; los datos específicos (salarios, cargas, rendimiento, capacidad,
categoría y especificaciones) no se pisan al actualizar un precio.
"""
from __future__ import annotations

TABLAS = {
    "MAT": ("catalogo_materiales",
            "codigo,descripcion,unidad,precio,indice_ipco,proveedor,fuente_precio,fecha_precio",
            "NEW.codigo,NEW.descripcion,NEW.unidad,NEW.precio,COALESCE(NEW.indice_inei,''),COALESCE(NEW.proveedor,''),COALESCE(NEW.fuente_precio,''),COALESCE(NEW.fecha_precio,'')",
            "codigo,descripcion,unidad,precio,indice_ipco,proveedor,fuente_precio,fecha_precio"),
    "MO": ("catalogo_mano_obra",
           "codigo,descripcion,unidad,precio,proveedor,fuente_precio,fecha_precio,cargo",
           "NEW.codigo,NEW.descripcion,NEW.unidad,NEW.precio,COALESCE(NEW.proveedor,''),COALESCE(NEW.fuente_precio,''),COALESCE(NEW.fecha_precio,''),NEW.descripcion",
           "codigo,descripcion,unidad,precio,proveedor,fuente_precio,fecha_precio"),
    "EQ": ("catalogo_equipos",
           "codigo,descripcion,unidad,precio,indice_ipco,proveedor,fuente_precio,fecha_precio,tarifa_horaria",
           "NEW.codigo,NEW.descripcion,NEW.unidad,NEW.precio,COALESCE(NEW.indice_inei,''),COALESCE(NEW.proveedor,''),COALESCE(NEW.fuente_precio,''),COALESCE(NEW.fecha_precio,''),CASE WHEN LOWER(NEW.unidad) IN ('h','hora','hh','hm') THEN NEW.precio END",
           "codigo,descripcion,unidad,precio,indice_ipco,proveedor,fuente_precio,fecha_precio,tarifa_horaria"),
    "SC": ("catalogo_servicios",
           "codigo,descripcion,unidad,precio,proveedor,fuente_precio,fecha_precio,especialidad",
           "NEW.codigo,NEW.descripcion,NEW.unidad,NEW.precio,COALESCE(NEW.proveedor,''),COALESCE(NEW.fuente_precio,''),COALESCE(NEW.fecha_precio,''),NEW.descripcion",
           "codigo,descripcion,unidad,precio,proveedor,fuente_precio,fecha_precio"),
}

TABLAS_SQL = """
CREATE TABLE IF NOT EXISTS catalogo_materiales (
 recurso_id INTEGER PRIMARY KEY REFERENCES recursos(id) ON DELETE CASCADE,
 codigo TEXT DEFAULT '', descripcion TEXT NOT NULL, unidad TEXT DEFAULT '',
 precio REAL DEFAULT 0, indice_ipco TEXT DEFAULT '', proveedor TEXT DEFAULT '',
 fuente_precio TEXT DEFAULT '', fecha_precio TEXT DEFAULT '',
 categoria TEXT DEFAULT '', marca TEXT DEFAULT '', especificacion TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS catalogo_mano_obra (
 recurso_id INTEGER PRIMARY KEY REFERENCES recursos(id) ON DELETE CASCADE,
 codigo TEXT DEFAULT '', descripcion TEXT NOT NULL, unidad TEXT DEFAULT '',
 precio REAL DEFAULT 0, proveedor TEXT DEFAULT '', fuente_precio TEXT DEFAULT '',
 fecha_precio TEXT DEFAULT '', cargo TEXT DEFAULT '', especialidad TEXT DEFAULT '',
 salario_mensual REAL, salario_hora REAL, jornada_horas REAL DEFAULT 8,
 cargas_sociales_pct REAL
);
CREATE TABLE IF NOT EXISTS catalogo_equipos (
 recurso_id INTEGER PRIMARY KEY REFERENCES recursos(id) ON DELETE CASCADE,
 codigo TEXT DEFAULT '', descripcion TEXT NOT NULL, unidad TEXT DEFAULT '',
 precio REAL DEFAULT 0, indice_ipco TEXT DEFAULT '', proveedor TEXT DEFAULT '',
 fuente_precio TEXT DEFAULT '', fecha_precio TEXT DEFAULT '',
 tarifa_horaria REAL, rendimiento REAL, capacidad TEXT DEFAULT '',
 marca TEXT DEFAULT '', modelo TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS catalogo_servicios (
 recurso_id INTEGER PRIMARY KEY REFERENCES recursos(id) ON DELETE CASCADE,
 codigo TEXT DEFAULT '', descripcion TEXT NOT NULL, unidad TEXT DEFAULT '',
 precio REAL DEFAULT 0, proveedor TEXT DEFAULT '', fuente_precio TEXT DEFAULT '',
 fecha_precio TEXT DEFAULT '', especialidad TEXT DEFAULT '', observaciones TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_cat_mat_codigo ON catalogo_materiales(codigo);
CREATE INDEX IF NOT EXISTS idx_cat_mo_codigo ON catalogo_mano_obra(codigo);
CREATE INDEX IF NOT EXISTS idx_cat_eq_codigo ON catalogo_equipos(codigo);
CREATE INDEX IF NOT EXISTS idx_cat_sc_codigo ON catalogo_servicios(codigo);
"""


def _upsert_sql(table: str, columns: str, values: str, where: str, update_columns: str) -> str:
    updates = ", ".join(f"{col}=excluded.{col}" for col in update_columns.split(","))
    return (f"INSERT INTO {table} ({columns}) SELECT {values} WHERE {where} "
            f"ON CONFLICT(recurso_id) DO UPDATE SET {updates};")


def _crear_triggers(conn) -> None:
    for evento in ("INSERT", "UPDATE"):
        nombre = "trg_recursos_catalogos_" + evento.lower()
        conn.execute(f"DROP TRIGGER IF EXISTS {nombre}")
        sql = [f"CREATE TRIGGER {nombre} AFTER {evento} ON recursos BEGIN"]
        for tipo, (tabla, columnas, valores, updates) in TABLAS.items():
            sql.append(f"DELETE FROM {tabla} WHERE recurso_id=NEW.id AND NEW.tipo!='{tipo}';")
            sql.append(_upsert_sql(tabla, "recurso_id," + columnas,
                                   "NEW.id," + valores, f"NEW.tipo='{tipo}'",
                                   updates))
        sql.append("END")
        conn.executescript("\n".join(sql))
    conn.execute("DROP TRIGGER IF EXISTS trg_recursos_catalogos_delete")
    conn.executescript("""
    CREATE TRIGGER trg_recursos_catalogos_delete AFTER DELETE ON recursos BEGIN
      DELETE FROM catalogo_materiales WHERE recurso_id=OLD.id;
      DELETE FROM catalogo_mano_obra WHERE recurso_id=OLD.id;
      DELETE FROM catalogo_equipos WHERE recurso_id=OLD.id;
      DELETE FROM catalogo_servicios WHERE recurso_id=OLD.id;
    END;
    """)


def migrar_catalogos_independientes(conn) -> dict[str, int]:
    """Migra los datos existentes sin cambiar IDs y conserva extensiones propias."""
    conn.executescript(TABLAS_SQL)
    _crear_triggers(conn)
    for tipo, (tabla, columnas, _valores, updates) in TABLAS.items():
        # 1=1 evita la ambigüedad del parser SQLite entre WHERE y ON CONFLICT.
        conn.execute(
            f"INSERT INTO {tabla} (recurso_id,{columnas}) "
            f"SELECT {('id,' + _valores.replace('NEW.', ''))} "
            f"FROM recursos WHERE tipo=? AND 1=1 "
            f"ON CONFLICT(recurso_id) DO UPDATE SET "
            + ", ".join(f"{col}=excluded.{col}" for col in updates.split(",")),
            (tipo,)
        )
    return {
        "materiales": conn.execute("SELECT COUNT(*) FROM catalogo_materiales").fetchone()[0],
        "mano_obra": conn.execute("SELECT COUNT(*) FROM catalogo_mano_obra").fetchone()[0],
        "equipos": conn.execute("SELECT COUNT(*) FROM catalogo_equipos").fetchone()[0],
        "servicios": conn.execute("SELECT COUNT(*) FROM catalogo_servicios").fetchone()[0],
    }
