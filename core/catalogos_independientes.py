# SPDX-License-Identifier: GPL-3.0-or-later
"""Catálogos ecuatorianos independientes sobre el registro común de recursos.

La tabla `recursos` se conserva como registro de compatibilidad porque APU,
presupuestos, reportes y bibliotecas existentes referencian sus IDs. Los datos
de cada familia se proyectan a tablas propias, consultables y extensibles:
materiales, mano de obra, equipos y servicios/subcontratos. No se crean
archivos SQLite separados: las FK permanecen dentro de una transacción.
"""
from __future__ import annotations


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

_TRIGGER_SQL = """
CREATE TRIGGER IF NOT EXISTS trg_recursos_catalogos_insert
AFTER INSERT ON recursos BEGIN
 DELETE FROM catalogo_materiales WHERE recurso_id=NEW.id;
 DELETE FROM catalogo_mano_obra WHERE recurso_id=NEW.id;
 DELETE FROM catalogo_equipos WHERE recurso_id=NEW.id;
 DELETE FROM catalogo_servicios WHERE recurso_id=NEW.id;
 INSERT OR REPLACE INTO catalogo_materiales
 (recurso_id,codigo,descripcion,unidad,precio,indice_ipco,proveedor,fuente_precio,fecha_precio)
 SELECT NEW.id,NEW.codigo,NEW.descripcion,NEW.unidad,NEW.precio,
        COALESCE(NEW.indice_inei,''),COALESCE(NEW.proveedor,''),
        COALESCE(NEW.fuente_precio,''),COALESCE(NEW.fecha_precio,'')
 WHERE NEW.tipo='MAT';
 INSERT OR REPLACE INTO catalogo_mano_obra
 (recurso_id,codigo,descripcion,unidad,precio,proveedor,fuente_precio,fecha_precio,cargo)
 SELECT NEW.id,NEW.codigo,NEW.descripcion,NEW.unidad,NEW.precio,
        COALESCE(NEW.proveedor,''),COALESCE(NEW.fuente_precio,''),
        COALESCE(NEW.fecha_precio,''),NEW.descripcion
 WHERE NEW.tipo='MO';
 INSERT OR REPLACE INTO catalogo_equipos
 (recurso_id,codigo,descripcion,unidad,precio,indice_ipco,proveedor,fuente_precio,fecha_precio,tarifa_horaria)
 SELECT NEW.id,NEW.codigo,NEW.descripcion,NEW.unidad,NEW.precio,
        COALESCE(NEW.indice_inei,''),COALESCE(NEW.proveedor,''),
        COALESCE(NEW.fuente_precio,''),COALESCE(NEW.fecha_precio,''),
        CASE WHEN LOWER(NEW.unidad) IN ('h','hora','hh','hm') THEN NEW.precio END
 WHERE NEW.tipo='EQ';
 INSERT OR REPLACE INTO catalogo_servicios
 (recurso_id,codigo,descripcion,unidad,precio,proveedor,fuente_precio,fecha_precio,especialidad)
 SELECT NEW.id,NEW.codigo,NEW.descripcion,NEW.unidad,NEW.precio,
        COALESCE(NEW.proveedor,''),COALESCE(NEW.fuente_precio,''),
        COALESCE(NEW.fecha_precio,''),NEW.descripcion
 WHERE NEW.tipo='SC';
END;
CREATE TRIGGER IF NOT EXISTS trg_recursos_catalogos_update
AFTER UPDATE OF codigo,descripcion,tipo,unidad,precio,indice_inei,proveedor,fuente_precio,fecha_precio
ON recursos BEGIN
 DELETE FROM catalogo_materiales WHERE recurso_id=NEW.id;
 DELETE FROM catalogo_mano_obra WHERE recurso_id=NEW.id;
 DELETE FROM catalogo_equipos WHERE recurso_id=NEW.id;
 DELETE FROM catalogo_servicios WHERE recurso_id=NEW.id;
 INSERT OR REPLACE INTO catalogo_materiales
 (recurso_id,codigo,descripcion,unidad,precio,indice_ipco,proveedor,fuente_precio,fecha_precio)
 SELECT NEW.id,NEW.codigo,NEW.descripcion,NEW.unidad,NEW.precio,
        COALESCE(NEW.indice_inei,''),COALESCE(NEW.proveedor,''),
        COALESCE(NEW.fuente_precio,''),COALESCE(NEW.fecha_precio,'')
 WHERE NEW.tipo='MAT';
 INSERT OR REPLACE INTO catalogo_mano_obra
 (recurso_id,codigo,descripcion,unidad,precio,proveedor,fuente_precio,fecha_precio,cargo)
 SELECT NEW.id,NEW.codigo,NEW.descripcion,NEW.unidad,NEW.precio,
        COALESCE(NEW.proveedor,''),COALESCE(NEW.fuente_precio,''),
        COALESCE(NEW.fecha_precio,''),NEW.descripcion
 WHERE NEW.tipo='MO';
 INSERT OR REPLACE INTO catalogo_equipos
 (recurso_id,codigo,descripcion,unidad,precio,indice_ipco,proveedor,fuente_precio,fecha_precio,tarifa_horaria)
 SELECT NEW.id,NEW.codigo,NEW.descripcion,NEW.unidad,NEW.precio,
        COALESCE(NEW.indice_inei,''),COALESCE(NEW.proveedor,''),
        COALESCE(NEW.fuente_precio,''),COALESCE(NEW.fecha_precio,''),
        CASE WHEN LOWER(NEW.unidad) IN ('h','hora','hh','hm') THEN NEW.precio END
 WHERE NEW.tipo='EQ';
 INSERT OR REPLACE INTO catalogo_servicios
 (recurso_id,codigo,descripcion,unidad,precio,proveedor,fuente_precio,fecha_precio,especialidad)
 SELECT NEW.id,NEW.codigo,NEW.descripcion,NEW.unidad,NEW.precio,
        COALESCE(NEW.proveedor,''),COALESCE(NEW.fuente_precio,''),
        COALESCE(NEW.fecha_precio,''),NEW.descripcion
 WHERE NEW.tipo='SC';
END;
CREATE TRIGGER IF NOT EXISTS trg_recursos_catalogos_delete
AFTER DELETE ON recursos BEGIN
 DELETE FROM catalogo_materiales WHERE recurso_id=OLD.id;
 DELETE FROM catalogo_mano_obra WHERE recurso_id=OLD.id;
 DELETE FROM catalogo_equipos WHERE recurso_id=OLD.id;
 DELETE FROM catalogo_servicios WHERE recurso_id=OLD.id;
END;
"""


def migrar_catalogos_independientes(conn) -> dict[str, int]:
    """Crea catálogos por familia y migra los recursos existentes sin perder IDs.

    La operación es idempotente. La tabla común sigue siendo el punto de
    compatibilidad de los APU actuales; los triggers mantienen actualizadas
    las tablas específicas al crear/editar recursos desde la aplicación.
    """
    conn.executescript(TABLAS_SQL)
    conn.executescript(_TRIGGER_SQL)
    conn.execute(
        """INSERT OR REPLACE INTO catalogo_materiales
           (recurso_id,codigo,descripcion,unidad,precio,indice_ipco,proveedor,fuente_precio,fecha_precio)
           SELECT id,codigo,descripcion,unidad,precio,COALESCE(indice_inei,''),
                  COALESCE(proveedor,''),COALESCE(fuente_precio,''),COALESCE(fecha_precio,'')
           FROM recursos WHERE tipo='MAT'"""
    )
    conn.execute(
        """INSERT OR REPLACE INTO catalogo_mano_obra
           (recurso_id,codigo,descripcion,unidad,precio,proveedor,fuente_precio,fecha_precio,cargo)
           SELECT id,codigo,descripcion,unidad,precio,COALESCE(proveedor,''),
                  COALESCE(fuente_precio,''),COALESCE(fecha_precio,''),descripcion
           FROM recursos WHERE tipo='MO'"""
    )
    conn.execute(
        """INSERT OR REPLACE INTO catalogo_equipos
           (recurso_id,codigo,descripcion,unidad,precio,indice_ipco,proveedor,fuente_precio,fecha_precio,tarifa_horaria)
           SELECT id,codigo,descripcion,unidad,precio,COALESCE(indice_inei,''),
                  COALESCE(proveedor,''),COALESCE(fuente_precio,''),COALESCE(fecha_precio,''),
                  CASE WHEN LOWER(unidad) IN ('h','hora','hh','hm') THEN precio END
           FROM recursos WHERE tipo='EQ'"""
    )
    conn.execute(
        """INSERT OR REPLACE INTO catalogo_servicios
           (recurso_id,codigo,descripcion,unidad,precio,proveedor,fuente_precio,fecha_precio,especialidad)
           SELECT id,codigo,descripcion,unidad,precio,COALESCE(proveedor,''),
                  COALESCE(fuente_precio,''),COALESCE(fecha_precio,''),descripcion
           FROM recursos WHERE tipo='SC'"""
    )
    return {
        'materiales': conn.execute("SELECT COUNT(*) FROM catalogo_materiales").fetchone()[0],
        'mano_obra': conn.execute("SELECT COUNT(*) FROM catalogo_mano_obra").fetchone()[0],
        'equipos': conn.execute("SELECT COUNT(*) FROM catalogo_equipos").fetchone()[0],
        'servicios': conn.execute("SELECT COUNT(*) FROM catalogo_servicios").fetchone()[0],
    }
