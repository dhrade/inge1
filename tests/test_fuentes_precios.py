"""Pruebas del registro de fuentes y precios de referencia ecuatorianos."""
import sqlite3

import pytest

from core.fuentes_precios import (
    aplicar_referencia, comparar_referencias, guardar_fuente,
    listar_referencias, migrar_fuentes_precios, registrar_referencia,
)


def _db():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.executescript("""
        CREATE TABLE recursos (
            id INTEGER PRIMARY KEY, codigo TEXT DEFAULT '', descripcion TEXT NOT NULL,
            tipo TEXT NOT NULL, unidad TEXT DEFAULT '', precio REAL DEFAULT 0,
            proveedor TEXT DEFAULT '', fuente_precio TEXT DEFAULT '',
            fecha_precio TEXT DEFAULT ''
        );
        CREATE TABLE recursos_precios_historial (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            recurso_id INTEGER REFERENCES recursos(id) ON DELETE SET NULL,
            codigo TEXT DEFAULT '', descripcion TEXT DEFAULT '',
            precio_anterior REAL, precio REAL NOT NULL,
            fuente_precio TEXT DEFAULT '', fecha_precio TEXT DEFAULT '',
            origen TEXT DEFAULT '', registrado_en TEXT DEFAULT CURRENT_TIMESTAMP,
            observacion TEXT DEFAULT ''
        );
        INSERT INTO recursos
          (id,codigo,descripcion,tipo,unidad,precio)
        VALUES (1,'MAT-01','Cemento Portland tipo GU','MAT','saco',8.50);
    """)
    migrar_fuentes_precios(conn)
    return conn


def test_migracion_idempotente():
    conn = _db()
    assert migrar_fuentes_precios(conn) == {"fuentes": 0, "referencias": 0}
    assert migrar_fuentes_precios(conn) == {"fuentes": 0, "referencias": 0}
    conn.close()


def test_fuentes_se_distinguen_por_tipo_y_ambito_y_actualizan_su_ficha():
    conn = _db()
    a = guardar_fuente(conn, nombre="Cámara de Construcción", tipo="gremial",
                       ambito_geografico="Guayaquil")
    b = guardar_fuente(conn, nombre="Cámara de Construcción", tipo="gremial",
                       ambito_geografico="Quito")
    a2 = guardar_fuente(conn, nombre="Cámara de Construcción", tipo="gremial",
                        ambito_geografico="Guayaquil", url="https://ejemplo.invalid")
    assert a == a2
    assert a != b
    assert conn.execute("SELECT url FROM fuentes_precios WHERE id=?", (a,)).fetchone()[0] == "https://ejemplo.invalid"
    conn.close()


def test_referencias_multiples_no_alteran_precio_activo_y_se_filtran_por_ciudad():
    conn = _db()
    f = guardar_fuente(conn, nombre="Lista gremial", tipo="gremial",
                       ambito_geografico="Guayas")
    registrar_referencia(conn, recurso_id=1, fuente_id=f, precio=9.10,
                         ciudad="Guayaquil", provincia="Guayas",
                         fecha_publicacion="2026-11-01", fecha_consulta="2026-11-05",
                         iva_incluido=True, estado_validacion="validado",
                         documento_ref="lista-noviembre.pdf", pagina_ref="12")
    registrar_referencia(conn, recurso_id=1, fuente_id=f, precio=9.40,
                         ciudad="Durán", provincia="Guayas",
                         fecha_consulta="2026-11-06", estado_validacion="pendiente")
    assert conn.execute("SELECT precio FROM recursos WHERE id=1").fetchone()[0] == 8.50
    assert len(listar_referencias(conn, recurso_id=1)) == 2
    assert len(listar_referencias(conn, recurso_id=1, ciudad="Guayaquil")) == 1
    assert len(listar_referencias(conn, recurso_id=1, solo_validadas=True)) == 1
    conn.close()


def test_comparador_exige_mismo_recurso_unidad_y_moneda_usd():
    conn = _db()
    registrar_referencia(conn, recurso_id=1, precio=9.10, unidad="saco", moneda="USD")
    registrar_referencia(conn, recurso_id=1, precio=9.40, unidad="kg", moneda="USD")
    registrar_referencia(conn, recurso_id=1, precio=10, unidad="saco", moneda="EUR")
    filas = comparar_referencias(conn, 1)
    assert len(filas) == 1
    assert filas[0]["precio"] == 9.10
    conn.close()


def test_aplicar_referencia_es_explicito_y_deja_historial():
    conn = _db()
    f = guardar_fuente(conn, nombre="Cotización proveedor", tipo="proveedor")
    rid = registrar_referencia(conn, recurso_id=1, fuente_id=f, precio=9.75,
                               ciudad="Guayaquil", provincia="Guayas",
                               fecha_consulta="2026-12-01", proveedor="Distribuidor X",
                               estado_validacion="validado")
    assert conn.execute("SELECT precio FROM recursos WHERE id=1").fetchone()[0] == 8.50
    aplicar_referencia(conn, rid)
    recurso = conn.execute(
        "SELECT precio,proveedor,fuente_precio,fecha_precio FROM recursos WHERE id=1"
    ).fetchone()
    assert tuple(recurso) == (9.75, "Distribuidor X", "Cotización proveedor", "2026-12-01")
    hist = conn.execute(
        "SELECT precio_anterior,precio,origen,observacion FROM recursos_precios_historial"
    ).fetchone()
    assert hist["precio_anterior"] == 8.50
    assert hist["precio"] == 9.75
    assert "Referencia #" in hist["observacion"]
    conn.close()


def test_no_permite_aplicar_referencia_pendiente_de_validacion():
    conn = _db()
    rid = registrar_referencia(conn, recurso_id=1, precio=9.20,
                               estado_validacion="pendiente")
    with pytest.raises(ValueError, match="Valide la fuente"):
        aplicar_referencia(conn, rid)
    assert conn.execute("SELECT precio FROM recursos WHERE id=1").fetchone()[0] == 8.50
    conn.close()


def test_valida_fechas_vigencia_y_unidad_antes_de_aplicar():
    conn = _db()
    with pytest.raises(ValueError):
        registrar_referencia(conn, recurso_id=1, precio=5,
                             fecha_consulta="01-12-2026")
    with pytest.raises(ValueError):
        registrar_referencia(conn, recurso_id=1, precio=5,
                             vigencia_desde="2026-12-10",
                             vigencia_hasta="2026-12-01")
    rid = registrar_referencia(conn, recurso_id=1, precio=5, unidad="kg",
                               estado_validacion="validado")
    with pytest.raises(ValueError, match="unidad"):
        aplicar_referencia(conn, rid)
    conn.close()
