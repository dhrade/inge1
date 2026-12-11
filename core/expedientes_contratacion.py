# SPDX-License-Identifier: GPL-3.0-or-later
"""Expedientes de contratación pública y privada (Ecuador).

No codifica umbrales ni requisitos legales fijos: cada expediente conserva
la versión del pliego/norma y la lista verificable aplicable a ese proceso.
"""
from __future__ import annotations
import sqlite3
import csv
import shutil
from pathlib import Path

ESTADOS = ("pendiente", "en_proceso", "cumplido", "no_aplica")
NATURALEZAS = ("publica", "privada")
APLICABILIDAD = ("por_verificar", "si", "no")


def migrar_expedientes_contratacion(conn: sqlite3.Connection) -> None:
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS expedientes_contratacion (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      proyecto_id INTEGER NOT NULL REFERENCES proyectos(id) ON DELETE CASCADE,
      naturaleza TEXT NOT NULL DEFAULT 'privada'
        CHECK(naturaleza IN ('publica','privada')),
      procedimiento TEXT DEFAULT '',
      objeto TEXT DEFAULT '',
      cpc_objeto TEXT DEFAULT '',
      presupuesto_referencial REAL,
      plazo_dias INTEGER,
      fase TEXT DEFAULT '',
      version_pliego TEXT DEFAULT '',
      version_normativa TEXT DEFAULT '',
      fuente_pliego TEXT DEFAULT '',
      vae_aplica TEXT NOT NULL DEFAULT 'por_verificar'
        CHECK(vae_aplica IN ('por_verificar','si','no')),
      vae_porcentaje REAL,
      desagregacion_aplica TEXT NOT NULL DEFAULT 'por_verificar'
        CHECK(desagregacion_aplica IN ('por_verificar','si','no')),
      participacion_ecuatoriana REAL,
      observaciones TEXT DEFAULT '',
      creado_en TEXT DEFAULT CURRENT_TIMESTAMP,
      actualizado_en TEXT DEFAULT CURRENT_TIMESTAMP
    );
    CREATE INDEX IF NOT EXISTS idx_expedientes_proyecto
      ON expedientes_contratacion(proyecto_id);
    CREATE TABLE IF NOT EXISTS requisitos_contratacion (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      expediente_id INTEGER NOT NULL REFERENCES expedientes_contratacion(id) ON DELETE CASCADE,
      fase TEXT DEFAULT '',
      requisito TEXT NOT NULL,
      detalle TEXT DEFAULT '',
      estado TEXT NOT NULL DEFAULT 'pendiente'
        CHECK(estado IN ('pendiente','en_proceso','cumplido','no_aplica')),
      exigido_en_pliego INTEGER NOT NULL DEFAULT 0,
      fuente TEXT DEFAULT '',
      archivo_referencia TEXT DEFAULT '',
      fecha_limite TEXT DEFAULT '',
      observaciones TEXT DEFAULT '',
      orden INTEGER DEFAULT 0,
      creado_en TEXT DEFAULT CURRENT_TIMESTAMP
    );
    CREATE INDEX IF NOT EXISTS idx_requisitos_expediente
      ON requisitos_contratacion(expediente_id, orden, id);
    CREATE TABLE IF NOT EXISTS documentos_expediente (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      expediente_id INTEGER NOT NULL REFERENCES expedientes_contratacion(id) ON DELETE CASCADE,
      requisito_id INTEGER REFERENCES requisitos_contratacion(id) ON DELETE SET NULL,
      fase TEXT NOT NULL DEFAULT '',
      tipo TEXT NOT NULL DEFAULT '',
      nombre TEXT NOT NULL,
      estado TEXT NOT NULL DEFAULT 'vigente'
        CHECK(estado IN ('borrador','en_revision','vigente','reemplazado','anulado')),
      creado_en TEXT DEFAULT CURRENT_TIMESTAMP,
      actualizado_en TEXT DEFAULT CURRENT_TIMESTAMP
    );
    CREATE INDEX IF NOT EXISTS idx_documentos_expediente
      ON documentos_expediente(expediente_id, fase, nombre);
    CREATE TABLE IF NOT EXISTS versiones_documento (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      documento_id INTEGER NOT NULL REFERENCES documentos_expediente(id) ON DELETE CASCADE,
      numero_version INTEGER NOT NULL,
      archivo_ruta TEXT NOT NULL DEFAULT '',
      fecha_documento TEXT DEFAULT '',
      fuente TEXT DEFAULT '',
      observaciones TEXT DEFAULT '',
      creado_en TEXT DEFAULT CURRENT_TIMESTAMP,
      UNIQUE(documento_id, numero_version)
    );
    CREATE INDEX IF NOT EXISTS idx_versiones_documento
      ON versiones_documento(documento_id, numero_version DESC);
    """)


def crear_expediente(conn, proyecto_id: int, naturaleza: str = "privada") -> int:
    if naturaleza not in NATURALEZAS:
        raise ValueError("Naturaleza debe ser publica o privada")
    cur = conn.execute(
      "INSERT INTO expedientes_contratacion(proyecto_id,naturaleza) VALUES (?,?)",
      (int(proyecto_id), naturaleza))
    conn.commit()
    return int(cur.lastrowid)


def listar_expedientes(conn, proyecto_id: int) -> list[dict]:
    return [dict(r) for r in conn.execute(
      "SELECT * FROM expedientes_contratacion WHERE proyecto_id=? ORDER BY id DESC",
      (int(proyecto_id),)).fetchall()]


def guardar_expediente(conn, expediente_id: int, datos: dict) -> None:
    campos = ("naturaleza","procedimiento","objeto","cpc_objeto",
      "presupuesto_referencial","plazo_dias","fase","version_pliego",
      "version_normativa","fuente_pliego","vae_aplica","vae_porcentaje",
      "desagregacion_aplica","participacion_ecuatoriana","observaciones")
    permitidos = {k: datos[k] for k in campos if k in datos}
    if "naturaleza" in permitidos and permitidos["naturaleza"] not in NATURALEZAS:
        raise ValueError("Naturaleza inválida")
    for k in ("vae_aplica","desagregacion_aplica"):
        if k in permitidos and permitidos[k] not in APLICABILIDAD:
            raise ValueError("Aplicabilidad inválida")
    if not permitidos:
        return
    asignacion = ", ".join(f"{k}=?" for k in permitidos)
    conn.execute(f"UPDATE expedientes_contratacion SET {asignacion}, actualizado_en=CURRENT_TIMESTAMP WHERE id=?",
                 (*permitidos.values(), int(expediente_id)))
    conn.commit()


def agregar_requisito(conn, expediente_id: int, requisito: str, **datos) -> int:
    nombre = (requisito or "").strip()
    if not nombre:
        raise ValueError("El requisito no puede estar vacío")
    estado = datos.get("estado", "pendiente")
    if estado not in ESTADOS:
        raise ValueError("Estado inválido")
    cur = conn.execute("""INSERT INTO requisitos_contratacion
      (expediente_id,fase,requisito,detalle,estado,exigido_en_pliego,fuente,
       archivo_referencia,fecha_limite,observaciones,orden)
      VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
      (int(expediente_id), datos.get("fase",""), nombre, datos.get("detalle",""),
       estado, int(bool(datos.get("exigido_en_pliego",False))), datos.get("fuente",""),
       datos.get("archivo_referencia",""), datos.get("fecha_limite",""),
       datos.get("observaciones",""), int(datos.get("orden",0))))
    conn.commit()
    return int(cur.lastrowid)


def listar_requisitos(conn, expediente_id: int) -> list[dict]:
    return [dict(r) for r in conn.execute(
      "SELECT * FROM requisitos_contratacion WHERE expediente_id=? ORDER BY orden,id",
      (int(expediente_id),)).fetchall()]


def actualizar_requisito(conn, requisito_id: int, **datos) -> None:
    campos = ("fase","requisito","detalle","estado","exigido_en_pliego","fuente",
              "archivo_referencia","fecha_limite","observaciones","orden")
    valores = {k:v for k,v in datos.items() if k in campos}
    if "estado" in valores and valores["estado"] not in ESTADOS:
        raise ValueError("Estado inválido")
    if "requisito" in valores and not str(valores["requisito"]).strip():
        raise ValueError("El requisito no puede estar vacío")
    if not valores:
        return
    sql = ", ".join(f"{k}=?" for k in valores)
    conn.execute(f"UPDATE requisitos_contratacion SET {sql} WHERE id=?",
                 (*valores.values(), int(requisito_id)))
    conn.commit()


def eliminar_requisito(conn, requisito_id: int) -> None:
    conn.execute("DELETE FROM requisitos_contratacion WHERE id=?", (int(requisito_id),))
    conn.commit()


COLUMNAS_REQUISITOS_CSV = (
    "fase", "requisito", "detalle", "exigido_en_pliego", "fuente",
    "archivo_referencia", "fecha_limite", "observaciones", "orden"
)


def leer_requisitos_csv(ruta: str) -> list[dict]:
    """Lee checklist CSV UTF-8/UTF-8-BOM sin modificar la base de datos."""
    with open(ruta, "r", encoding="utf-8-sig", newline="") as archivo:
        lector = csv.DictReader(archivo)
        if not lector.fieldnames:
            raise ValueError("El CSV no contiene encabezados")
        faltantes = {"requisito"} - {str(x).strip().lower() for x in lector.fieldnames}
        if faltantes:
            raise ValueError("Falta la columna obligatoria: requisito")
        filas = []
        for numero, fila in enumerate(lector, start=2):
            normal = {(k or "").strip().lower(): (v or "").strip()
                      for k, v in fila.items() if k is not None}
            nombre = normal.get("requisito", "")
            if not nombre:
                continue
            marca = normal.get("exigido_en_pliego", "").lower()
            if marca not in ("", "0", "no", "false", "1", "si", "sí", "true"):
                raise ValueError(f"Valor inválido en exigido_en_pliego, fila {numero}")
            orden_txt = normal.get("orden", "")
            try:
                orden = int(orden_txt) if orden_txt else numero
            except ValueError as exc:
                raise ValueError(f"Orden inválido en fila {numero}") from exc
            filas.append({
                "fase": normal.get("fase", ""),
                "requisito": nombre,
                "detalle": normal.get("detalle", ""),
                "exigido_en_pliego": marca in ("1", "si", "sí", "true"),
                "fuente": normal.get("fuente", ""),
                "archivo_referencia": normal.get("archivo_referencia", ""),
                "fecha_limite": normal.get("fecha_limite", ""),
                "observaciones": normal.get("observaciones", ""),
                "orden": orden,
            })
    return filas


def importar_requisitos_csv(conn: sqlite3.Connection, expediente_id: int, ruta: str) -> int:
    """Importa un checklist validado en una única transacción; no reemplaza filas existentes."""
    filas = leer_requisitos_csv(ruta)
    conn.execute("SAVEPOINT importar_checklist")
    try:
        for fila in filas:
            conn.execute("""INSERT INTO requisitos_contratacion
              (expediente_id,fase,requisito,detalle,estado,exigido_en_pliego,fuente,
               archivo_referencia,fecha_limite,observaciones,orden)
              VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
              (int(expediente_id), fila["fase"], fila["requisito"], fila["detalle"],
               "pendiente", int(fila["exigido_en_pliego"]), fila["fuente"],
               fila["archivo_referencia"], fila["fecha_limite"], fila["observaciones"],
               int(fila["orden"])))
        conn.execute("RELEASE SAVEPOINT importar_checklist")
    except Exception:
        conn.execute("ROLLBACK TO SAVEPOINT importar_checklist")
        conn.execute("RELEASE SAVEPOINT importar_checklist")
        raise
    conn.commit()
    return len(filas)


def exportar_requisitos_csv(conn: sqlite3.Connection, expediente_id: int, ruta: str) -> int:
    """Exporta los requisitos de un expediente en formato compatible con Excel."""
    filas = listar_requisitos(conn, expediente_id)
    with open(ruta, "w", encoding="utf-8-sig", newline="") as archivo:
        escritor = csv.DictWriter(archivo, fieldnames=COLUMNAS_REQUISITOS_CSV,
                                  extrasaction="ignore")
        escritor.writeheader()
        escritor.writerows(filas)
    return len(filas)


def crear_plantilla_requisitos_csv(ruta: str) -> None:
    """Genera una plantilla vacía; no presume requisitos oficiales."""
    with open(ruta, "w", encoding="utf-8-sig", newline="") as archivo:
        escritor = csv.DictWriter(archivo, fieldnames=COLUMNAS_REQUISITOS_CSV)
        escritor.writeheader()


ESTADOS_DOCUMENTO = ("borrador", "en_revision", "vigente", "reemplazado", "anulado")


def crear_documento(conn: sqlite3.Connection, expediente_id: int, nombre: str,
                    archivo_ruta: str = "", fase: str = "", tipo: str = "",
                    fecha_documento: str = "", fuente: str = "",
                    observaciones: str = "", requisito_id: int | None = None) -> int:
    """Registra un documento y su primera versión; el archivo permanece en su ubicación."""
    titulo = (nombre or "").strip()
    if not titulo:
        raise ValueError("El nombre del documento no puede estar vacío")
    if requisito_id is not None:
        vinculo = conn.execute(
            "SELECT 1 FROM requisitos_contratacion WHERE id=? AND expediente_id=?",
            (int(requisito_id), int(expediente_id))).fetchone()
        if not vinculo:
            raise ValueError("El requisito seleccionado no pertenece a este expediente")
    cur = conn.execute(
        """INSERT INTO documentos_expediente
           (expediente_id,requisito_id,fase,tipo,nombre)
           VALUES (?,?,?,?,?)""",
        (int(expediente_id), requisito_id, fase or "", tipo or "", titulo))
    documento_id = int(cur.lastrowid)
    conn.execute(
        """INSERT INTO versiones_documento
           (documento_id,numero_version,archivo_ruta,fecha_documento,fuente,observaciones)
           VALUES (?,1,?,?,?,?)""",
        (documento_id, archivo_ruta or "", fecha_documento or "", fuente or "",
         observaciones or ""))
    conn.commit()
    return documento_id


def almacenar_archivo_documento(expediente_id: int, documento_id: int,
                               numero_version: int, ruta_origen: str) -> str:
    """Copia el archivo a uploads/expedientes/<exp>/<doc>/vN y devuelve la ruta."""
    origen = Path(ruta_origen).expanduser()
    if not origen.is_file():
        raise ValueError("El archivo seleccionado no existe o no es un archivo")
    if int(numero_version) < 1:
        raise ValueError("El número de versión debe ser positivo")
    from core.config import UPLOADS_DIR
    nombre = origen.name.strip()
    if not nombre or nombre in (".", "..") or Path(nombre).name != nombre:
        raise ValueError("Nombre de archivo no válido")
    destino_dir = (UPLOADS_DIR / "expedientes" / str(int(expediente_id)) /
                   str(int(documento_id)) / f"v{int(numero_version)}")
    destino_dir.mkdir(parents=True, exist_ok=True)
    destino = destino_dir / nombre
    if destino.exists():
        raise FileExistsError("Ya existe un archivo con ese nombre en esta versión")
    shutil.copy2(origen, destino)
    # UPLOADS_DIR vive dentro de USER_DATA_DIR en producción. Usar su
    # directorio padre como raíz mantiene la ruta relativa portable y permite
    # configurar UPLOADS_DIR de forma aislada en pruebas/instalaciones.
    return str(destino.relative_to(UPLOADS_DIR.parent))


def resolver_ruta_archivo_documento(archivo_ruta: str) -> Path:
    """Resuelve rutas nuevas relativas a USER_DATA_DIR y conserva rutas absolutas antiguas."""
    ruta = Path(archivo_ruta or "").expanduser()
    if ruta.is_absolute():
        return ruta
    # Las rutas nuevas se guardan relativas a UPLOADS_DIR.parent
    # (normalmente USER_DATA_DIR), que también es la raíz portable al resolver.
    from core.config import UPLOADS_DIR
    return UPLOADS_DIR.parent / ruta


def actualizar_ruta_version_documento(conn: sqlite3.Connection, documento_id: int,
                                      numero_version: int, archivo_ruta: str) -> None:
    ruta = (archivo_ruta or "").strip()
    if not ruta:
        raise ValueError("La ruta del archivo no puede estar vacía")
    cur = conn.execute(
        "UPDATE versiones_documento SET archivo_ruta=? WHERE documento_id=? AND numero_version=?",
        (ruta, int(documento_id), int(numero_version)))
    if cur.rowcount != 1:
        raise ValueError("No existe esa versión del documento")
    conn.commit()


def eliminar_documento(conn: sqlite3.Connection, documento_id: int) -> None:
    """Elimina el registro documental y sus versiones, no los archivos físicos."""
    conn.execute("DELETE FROM documentos_expediente WHERE id=?", (int(documento_id),))
    conn.commit()

def listar_documentos(conn: sqlite3.Connection, expediente_id: int) -> list[dict]:
    """Lista documentos con su versión más reciente, sin ocultar el historial."""
    filas = conn.execute(
        """SELECT d.*, v.id AS version_id, v.numero_version, v.archivo_ruta,
                  v.fecha_documento, v.fuente, v.observaciones AS nota_version
           FROM documentos_expediente d
           LEFT JOIN versiones_documento v ON v.id = (
             SELECT v2.id FROM versiones_documento v2
             WHERE v2.documento_id=d.id
             ORDER BY v2.numero_version DESC LIMIT 1)
           WHERE d.expediente_id=?
           ORDER BY d.fase, d.nombre, d.id""",
        (int(expediente_id),)).fetchall()
    return [dict(r) for r in filas]


def listar_versiones_documento(conn: sqlite3.Connection, documento_id: int) -> list[dict]:
    return [dict(r) for r in conn.execute(
        """SELECT * FROM versiones_documento WHERE documento_id=?
           ORDER BY numero_version DESC""", (int(documento_id),)).fetchall()]


def registrar_version_documento(conn: sqlite3.Connection, documento_id: int,
                                archivo_ruta: str, fecha_documento: str = "",
                                fuente: str = "", observaciones: str = "") -> int:
    """Añade una versión; nunca sobrescribe ni elimina la versión anterior."""
    ruta = (archivo_ruta or "").strip()
    if not ruta:
        raise ValueError("Selecciona el archivo de la nueva versión")
    fila = conn.execute(
        "SELECT id FROM documentos_expediente WHERE id=?", (int(documento_id),)
    ).fetchone()
    if not fila:
        raise ValueError("El documento no existe")
    actual = conn.execute(
        "SELECT COALESCE(MAX(numero_version),0) FROM versiones_documento WHERE documento_id=?",
        (int(documento_id),)).fetchone()[0]
    numero = int(actual) + 1
    conn.execute(
        """INSERT INTO versiones_documento
           (documento_id,numero_version,archivo_ruta,fecha_documento,fuente,observaciones)
           VALUES (?,?,?,?,?,?)""",
        (int(documento_id), numero, ruta, fecha_documento or "", fuente or "",
         observaciones or ""))
    conn.execute(
        "UPDATE documentos_expediente SET actualizado_en=CURRENT_TIMESTAMP WHERE id=?",
        (int(documento_id),))
    conn.commit()
    return numero


def actualizar_documento(conn: sqlite3.Connection, documento_id: int, **datos) -> None:
    campos = ("fase", "tipo", "nombre", "estado", "requisito_id")
    valores = {k: v for k, v in datos.items() if k in campos}
    if "nombre" in valores and not str(valores["nombre"]).strip():
        raise ValueError("El nombre del documento no puede estar vacío")
    if "estado" in valores and valores["estado"] not in ESTADOS_DOCUMENTO:
        raise ValueError("Estado documental inválido")
    if valores.get("requisito_id") is not None:
        actual = conn.execute(
            "SELECT expediente_id FROM documentos_expediente WHERE id=?",
            (int(documento_id),)).fetchone()
        vinculo = conn.execute(
            "SELECT 1 FROM requisitos_contratacion WHERE id=? AND expediente_id=?",
            (int(valores["requisito_id"]), int(actual["expediente_id"]) if actual else -1)
        ).fetchone()
        if not vinculo:
            raise ValueError("El requisito seleccionado no pertenece a este expediente")
    if not valores:
        return
    sql = ", ".join(f"{k}=?" for k in valores)
    conn.execute(
        f"UPDATE documentos_expediente SET {sql}, actualizado_en=CURRENT_TIMESTAMP WHERE id=?",
        (*valores.values(), int(documento_id)))
    conn.commit()
