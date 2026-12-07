"""Taxonomía de obras configurable y ampliable de Presupuesto Ec."""
import sqlite3

import pytest

from core.catalogo_obras import (
    migrar_catalogo_obras, listar_tipos_obra, listar_especialidades,
    crear_tipo_obra, crear_especialidad, asignar_clasificacion_rubro,
    cambiar_estado_tipo_obra, cambiar_estado_especialidad,
)


def _db():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.executescript("""
        CREATE TABLE biblioteca_cu (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            descripcion TEXT NOT NULL,
            unidad TEXT DEFAULT '',
            rendimiento REAL DEFAULT 1,
            costo_unitario REAL DEFAULT 0,
            grupo TEXT DEFAULT '',
            especificaciones TEXT DEFAULT '',
            usos INTEGER DEFAULT 0
        );
        INSERT INTO biblioteca_cu(descripcion,unidad) VALUES
            ('Excavación de zanja','m3');
    """)
    return conn


def test_migracion_crea_catalogos_iniciales_y_es_idempotente():
    conn = _db()
    primero = migrar_catalogo_obras(conn)
    segundo = migrar_catalogo_obras(conn)
    assert primero == segundo
    assert primero["tipos"] >= 7
    assert primero["especialidades"] >= 30
    nombres = {x["nombre"] for x in listar_tipos_obra(conn)}
    assert {"Edificaciones", "Vías y pavimentos", "Canalizaciones y redes"} <= nombres
    conn.close()


def test_se_pueden_ampliar_tipos_y_especialidades_sin_codigo_nuevo():
    conn = _db()
    migrar_catalogo_obras(conn)
    tipo_id = crear_tipo_obra(conn, "FERRO", "Ferrocarriles", "Infraestructura ferroviaria")
    esp_id = crear_especialidad(conn, tipo_id, "Vía férrea")
    assert listar_especialidades(conn, tipo_id)[0]["id"] == esp_id
    assert listar_especialidades(conn, tipo_id)[0]["nombre"] == "Vía férrea"
    conn.close()


def test_rubro_biblioteca_se_clasifica_y_valida_relacion_tipo_especialidad():
    conn = _db()
    migrar_catalogo_obras(conn)
    tipos = {x["codigo"]: x["id"] for x in listar_tipos_obra(conn)}
    vias = tipos["VIAS"]
    redes = tipos["REDES"]
    esp = listar_especialidades(conn, vias)[0]["id"]
    asignar_clasificacion_rubro(conn, 1, vias, esp)
    row = conn.execute(
        "SELECT tipo_obra_id,especialidad_id FROM biblioteca_cu WHERE id=1"
    ).fetchone()
    assert tuple(row) == (vias, esp)
    with pytest.raises(ValueError):
        asignar_clasificacion_rubro(conn, 1, redes, esp)
    conn.close()


def test_desactivar_no_borra_tipos_especialidades_ni_rubros_historicos():
    conn = _db()
    migrar_catalogo_obras(conn)
    tipo = crear_tipo_obra(conn, "FERRO", "Ferrocarriles")
    esp = crear_especialidad(conn, tipo, "Vía férrea")
    asignar_clasificacion_rubro(conn, 1, tipo, esp)
    cambiar_estado_especialidad(conn, esp, False)
    cambiar_estado_tipo_obra(conn, tipo, False)
    assert conn.execute("SELECT COUNT(*) FROM tipos_obra WHERE id=?", (tipo,)).fetchone()[0] == 1
    assert conn.execute("SELECT activo FROM tipos_obra WHERE id=?", (tipo,)).fetchone()[0] == 0
    assert tuple(conn.execute("SELECT tipo_obra_id,especialidad_id FROM biblioteca_cu WHERE id=1").fetchone()) == (tipo, esp)
    with pytest.raises(ValueError):
        crear_especialidad(conn, tipo, "Nueva especialidad")
    conn.close()
