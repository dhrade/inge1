"""Pruebas de los catálogos independientes de Ecuador."""
import sqlite3

from core.catalogos_independientes import migrar_catalogos_independientes


def _db():
    conn = sqlite3.connect(":memory:")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.executescript("""
        CREATE TABLE recursos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            codigo TEXT DEFAULT '', descripcion TEXT NOT NULL, tipo TEXT NOT NULL,
            unidad TEXT DEFAULT '', precio REAL DEFAULT 0,
            indice_inei TEXT DEFAULT '', proveedor TEXT DEFAULT '',
            fuente_precio TEXT DEFAULT '', fecha_precio TEXT DEFAULT ''
        );
        INSERT INTO recursos
          (codigo,descripcion,tipo,unidad,precio,indice_inei,proveedor,fuente_precio,fecha_precio)
        VALUES
          ('MAT-1','Cemento','MAT','saco',8.5,'123456789','Proveedor A','Lista','2026-12-01'),
          ('MO-1','Maestro albañil','MO','hh',5.2,'','', 'Manual','2026-12-02'),
          ('EQ-1','Mezcladora','EQ','hora',4.0,'987654321','','Tarifa','2026-12-03'),
          ('SC-1','Instalación eléctrica','SC','punto',12.0,'','','Cotización','2026-12-04');
    """)
    return conn


def test_migra_recursos_legacy_a_tablas_independientes():
    conn = _db()
    counts = migrar_catalogos_independientes(conn)
    assert counts == {'materiales': 1, 'mano_obra': 1, 'equipos': 1, 'servicios': 1}
    mat = conn.execute("SELECT codigo,precio,indice_ipco FROM catalogo_materiales").fetchone()
    assert mat == ('MAT-1', 8.5, '123456789')
    mo = conn.execute("SELECT cargo,salario_hora FROM catalogo_mano_obra").fetchone()
    assert mo == ('Maestro albañil', None)
    eq = conn.execute("SELECT tarifa_horaria FROM catalogo_equipos").fetchone()
    assert eq == (4.0,)
    assert conn.execute("SELECT especialidad FROM catalogo_servicios").fetchone() == ('Instalación eléctrica',)
    conn.close()


def test_catalogos_se_sincronizan_con_altas_ediciones_y_cambios_de_tipo():
    conn = _db()
    migrar_catalogos_independientes(conn)
    cur = conn.execute(
        "INSERT INTO recursos(codigo,descripcion,tipo,unidad,precio) VALUES(?,?,?,?,?)",
        ('MAT-2','Arena','MAT','m3',20)
    )
    rid = cur.lastrowid
    assert conn.execute("SELECT precio FROM catalogo_materiales WHERE recurso_id=?", (rid,)).fetchone() == (20.0,)

    conn.execute("UPDATE recursos SET precio=?,tipo=? WHERE id=?", (25,'EQ',rid))
    assert conn.execute("SELECT 1 FROM catalogo_materiales WHERE recurso_id=?", (rid,)).fetchone() is None
    assert conn.execute("SELECT precio FROM catalogo_equipos WHERE recurso_id=?", (rid,)).fetchone() == (25.0,)

    conn.execute("DELETE FROM recursos WHERE id=?", (rid,))
    assert conn.execute("SELECT 1 FROM catalogo_equipos WHERE recurso_id=?", (rid,)).fetchone() is None
    conn.close()


def test_migracion_es_idempotente_y_no_duplica_registros():
    conn = _db()
    migrar_catalogos_independientes(conn)
    counts = migrar_catalogos_independientes(conn)
    assert counts == {'materiales': 1, 'mano_obra': 1, 'equipos': 1, 'servicios': 1}
    conn.close()


def test_migracion_y_actualizacion_no_pisan_campos_especificos():
    conn = _db()
    migrar_catalogos_independientes(conn)
    conn.execute(
        "UPDATE catalogo_mano_obra SET salario_mensual=850, salario_hora=5.2, "
        "jornada_horas=8, cargas_sociales_pct=35, especialidad='Albañilería' "
        "WHERE recurso_id=(SELECT id FROM recursos WHERE codigo='MO-1')"
    )
    conn.execute(
        "UPDATE catalogo_equipos SET rendimiento=12, capacidad='400 litros', "
        "marca='Marca de prueba' WHERE recurso_id=(SELECT id FROM recursos WHERE codigo='EQ-1')"
    )
    migrar_catalogos_independientes(conn)
    mo = conn.execute(
        "SELECT salario_mensual,salario_hora,jornada_horas,cargas_sociales_pct,especialidad "
        "FROM catalogo_mano_obra"
    ).fetchone()
    assert mo == (850.0, 5.2, 8.0, 35.0, 'Albañilería')
    eq = conn.execute(
        "SELECT rendimiento,capacidad,marca FROM catalogo_equipos"
    ).fetchone()
    assert eq == (12.0, '400 litros', 'Marca de prueba')

    # La tarifa horaria debe acompañar al precio común cuando la unidad es hora.
    conn.execute("UPDATE recursos SET precio=5.0 WHERE codigo='EQ-1'")
    eq = conn.execute(
        "SELECT precio,tarifa_horaria,rendimiento,capacidad FROM catalogo_equipos"
    ).fetchone()
    assert eq == (5.0, 5.0, 12.0, '400 litros')

    conn.execute("UPDATE recursos SET precio=6.0 WHERE codigo='MO-1'")
    mo = conn.execute(
        "SELECT precio,salario_mensual,especialidad FROM catalogo_mano_obra"
    ).fetchone()
    assert mo == (6.0, 850.0, 'Albañilería')
    conn.close()
