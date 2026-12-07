# SPDX-License-Identifier: GPL-3.0-or-later
"""Taxonomía ampliable de tipos de obra y especialidades de Presupuesto Ec.

Los tipos y especialidades son datos configurables, no constantes del programa.
Los rubros reutilizables siguen almacenados en biblioteca_cu y se vinculan a
esta taxonomía mediante claves foráneas opcionales.
"""
from __future__ import annotations

TIPOS_INICIALES = (
    ("EDIF", "Edificaciones", "Viviendas, edificios, locales, bodegas y remodelaciones"),
    ("VIAS", "Vías y pavimentos", "Vías urbanas y rurales, pavimentos y señalización"),
    ("REDES", "Canalizaciones y redes", "Agua potable, alcantarillado, electricidad y telecomunicaciones"),
    ("CERR", "Cerramientos y obras exteriores", "Muros, cercas, portones, aceras y accesos"),
    ("TIERR", "Movimiento de tierras", "Excavación, relleno, transporte y compactación"),
    ("CIVIL", "Obras civiles especiales", "Puentes, alcantarillas, muros de contención y obras hidráulicas"),
    ("INFRA", "Infraestructura y servicios", "Urbanizaciones, plantas, instalaciones e infraestructura"),
)

ESPECIALIDADES_INICIALES = {
    "EDIF": ("Obras preliminares", "Cimentaciones", "Estructuras", "Mampostería",
             "Instalaciones hidrosanitarias", "Instalaciones eléctricas",
             "Acabados", "Carpintería, mobiliario y equipamiento", "Cubiertas e impermeabilización"),
    "VIAS": ("Replanteo y preparación", "Movimiento de tierras", "Subrasante, subbase y base",
             "Pavimentos flexibles", "Pavimentos rígidos", "Adoquinados y bordillos",
             "Drenaje vial", "Señalización y seguridad vial"),
    "REDES": ("Agua potable", "Alcantarillado sanitario", "Alcantarillado pluvial",
              "Canalización eléctrica", "Telecomunicaciones", "Pozos y cámaras"),
    "CERR": ("Cerramientos de bloque y hormigón", "Cercas y mallas", "Portones y accesos",
             "Aceras y patios", "Muros perimetrales"),
    "TIERR": ("Excavaciones", "Rellenos", "Desalojo y transporte", "Compactación",
              "Conformación y estabilización de taludes"),
    "CIVIL": ("Puentes y estructuras", "Alcantarillas", "Muros de contención",
              "Canales y obras hidráulicas", "Cimentaciones especiales"),
    "INFRA": ("Urbanizaciones", "Plantas de tratamiento", "Redes contra incendios",
              "Instalaciones industriales", "Sistemas de bombeo"),
}


def migrar_catalogo_obras(conn) -> dict:
    """Crea taxonomía editable y añade vínculos opcionales a biblioteca_cu."""
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS tipos_obra (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            codigo TEXT NOT NULL UNIQUE,
            nombre TEXT NOT NULL COLLATE NOCASE UNIQUE,
            descripcion TEXT DEFAULT '',
            activo INTEGER NOT NULL DEFAULT 1 CHECK (activo IN (0,1)),
            creado_en TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS especialidades_obra (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tipo_obra_id INTEGER NOT NULL REFERENCES tipos_obra(id) ON DELETE RESTRICT,
            nombre TEXT NOT NULL COLLATE NOCASE,
            descripcion TEXT DEFAULT '',
            activo INTEGER NOT NULL DEFAULT 1 CHECK (activo IN (0,1)),
            creado_en TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(tipo_obra_id, nombre)
        );
        CREATE INDEX IF NOT EXISTS idx_especialidades_tipo
            ON especialidades_obra(tipo_obra_id, activo, nombre);
    """)
    columnas = {r[1] for r in conn.execute("PRAGMA table_info(biblioteca_cu)")}
    if "tipo_obra_id" not in columnas:
        conn.execute("ALTER TABLE biblioteca_cu ADD COLUMN tipo_obra_id INTEGER REFERENCES tipos_obra(id) ON DELETE SET NULL")
    if "especialidad_id" not in columnas:
        conn.execute("ALTER TABLE biblioteca_cu ADD COLUMN especialidad_id INTEGER REFERENCES especialidades_obra(id) ON DELETE SET NULL")
    if "codigo" not in columnas:
        conn.execute("ALTER TABLE biblioteca_cu ADD COLUMN codigo TEXT DEFAULT ''")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_biblioteca_cu_tipo_obra ON biblioteca_cu(tipo_obra_id, especialidad_id)")
    for codigo, nombre, descripcion in TIPOS_INICIALES:
        conn.execute(
            "INSERT OR IGNORE INTO tipos_obra(codigo,nombre,descripcion) VALUES(?,?,?)",
            (codigo, nombre, descripcion),
        )
    ids = {r["codigo"]: r["id"] for r in conn.execute("SELECT id,codigo FROM tipos_obra")}
    for codigo, nombres in ESPECIALIDADES_INICIALES.items():
        tipo_id = ids.get(codigo)
        if not tipo_id:
            continue
        for nombre in nombres:
            conn.execute(
                "INSERT OR IGNORE INTO especialidades_obra(tipo_obra_id,nombre) VALUES(?,?)",
                (tipo_id, nombre),
            )
    conn.commit()
    return {
        "tipos": conn.execute("SELECT COUNT(*) FROM tipos_obra").fetchone()[0],
        "especialidades": conn.execute("SELECT COUNT(*) FROM especialidades_obra").fetchone()[0],
    }


def listar_tipos_obra(conn, incluir_inactivos: bool = False) -> list[dict]:
    sql = "SELECT * FROM tipos_obra"
    if not incluir_inactivos:
        sql += " WHERE activo=1"
    sql += " ORDER BY nombre COLLATE NOCASE"
    return [dict(r) for r in conn.execute(sql)]


def listar_especialidades(conn, tipo_obra_id: int, incluir_inactivos: bool = False) -> list[dict]:
    sql = "SELECT * FROM especialidades_obra WHERE tipo_obra_id=?"
    args = [tipo_obra_id]
    if not incluir_inactivos:
        sql += " AND activo=1"
    sql += " ORDER BY nombre COLLATE NOCASE"
    return [dict(r) for r in conn.execute(sql, args)]


def crear_tipo_obra(conn, codigo: str, nombre: str, descripcion: str = "") -> int:
    codigo, nombre = (codigo or "").strip().upper(), (nombre or "").strip()
    if not codigo or not nombre:
        raise ValueError("El código y el nombre del tipo de obra son obligatorios.")
    cur = conn.execute(
        "INSERT INTO tipos_obra(codigo,nombre,descripcion) VALUES(?,?,?)",
        (codigo, nombre, (descripcion or "").strip()),
    )
    conn.commit()
    return cur.lastrowid


def crear_especialidad(conn, tipo_obra_id: int, nombre: str, descripcion: str = "") -> int:
    nombre = (nombre or "").strip()
    if not nombre:
        raise ValueError("El nombre de la especialidad es obligatorio.")
    existe = conn.execute("SELECT 1 FROM tipos_obra WHERE id=? AND activo=1", (tipo_obra_id,)).fetchone()
    if not existe:
        raise ValueError("El tipo de obra no existe o está inactivo.")
    cur = conn.execute(
        "INSERT INTO especialidades_obra(tipo_obra_id,nombre,descripcion) VALUES(?,?,?)",
        (tipo_obra_id, nombre, (descripcion or "").strip()),
    )
    conn.commit()
    return cur.lastrowid


def cambiar_estado_tipo_obra(conn, tipo_obra_id: int, activo: bool) -> None:
    conn.execute("UPDATE tipos_obra SET activo=? WHERE id=?", (int(bool(activo)), tipo_obra_id))
    conn.commit()


def cambiar_estado_especialidad(conn, especialidad_id: int, activo: bool) -> None:
    conn.execute("UPDATE especialidades_obra SET activo=? WHERE id=?", (int(bool(activo)), especialidad_id))
    conn.commit()


def asignar_clasificacion_rubro(conn, cu_id: int, tipo_obra_id: int | None,
                                especialidad_id: int | None) -> None:
    """Clasifica un rubro de biblioteca; permite dejar ambos vínculos vacíos."""
    if especialidad_id is not None:
        row = conn.execute(
            "SELECT tipo_obra_id,activo FROM especialidades_obra WHERE id=?",
            (especialidad_id,),
        ).fetchone()
        if not row or not row["activo"] or row["tipo_obra_id"] != tipo_obra_id:
            raise ValueError("La especialidad debe pertenecer al tipo de obra seleccionado y estar activa.")
    if tipo_obra_id is not None:
        row = conn.execute("SELECT activo FROM tipos_obra WHERE id=?", (tipo_obra_id,)).fetchone()
        if not row or not row["activo"]:
            raise ValueError("El tipo de obra seleccionado no existe o está inactivo.")
    cur = conn.execute(
        "UPDATE biblioteca_cu SET tipo_obra_id=?,especialidad_id=? WHERE id=?",
        (tipo_obra_id, especialidad_id, cu_id),
    )
    if cur.rowcount == 0:
        raise ValueError("El rubro no existe.")
    conn.commit()
