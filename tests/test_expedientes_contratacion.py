import sqlite3
import pytest
from core.expedientes_contratacion import (
    migrar_expedientes_contratacion, crear_expediente, listar_expedientes,
    guardar_expediente, agregar_requisito, listar_requisitos,
    actualizar_requisito, eliminar_requisito,
    leer_requisitos_csv, importar_requisitos_csv, exportar_requisitos_csv,
    crear_plantilla_requisitos_csv,
)

@pytest.fixture
def conn():
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    c.execute("CREATE TABLE proyectos(id INTEGER PRIMARY KEY, nombre TEXT)")
    c.execute("INSERT INTO proyectos VALUES(1,'Obra de prueba')")
    migrar_expedientes_contratacion(c)
    yield c
    c.close()

def test_expediente_publico_y_cpc_objeto_opcional(conn):
    eid = crear_expediente(conn, 1, "publica")
    guardar_expediente(conn, eid, {"procedimiento":"Licitación de obras",
      "objeto":"Construcción de vía", "cpc_objeto":"532900011",
      "vae_aplica":"por_verificar"})
    e = listar_expedientes(conn,1)[0]
    assert e["naturaleza"] == "publica"
    assert e["cpc_objeto"] == "532900011"
    assert e["vae_aplica"] == "por_verificar"

def test_requisitos_editables_y_borrado_cascada(conn):
    eid = crear_expediente(conn,1)
    rid = agregar_requisito(conn,eid,"Metodología",fase="oferta",
      exigido_en_pliego=True,fuente="Pliego v2")
    actualizar_requisito(conn,rid,estado="cumplido")
    assert listar_requisitos(conn,eid)[0]["estado"] == "cumplido"
    eliminar_requisito(conn,rid)
    assert listar_requisitos(conn,eid) == []

def test_rechaza_estado_invalido(conn):
    eid = crear_expediente(conn,1)
    with pytest.raises(ValueError):
        agregar_requisito(conn,eid,"Garantía",estado="obligatorio")

def test_un_proyecto_puede_tener_expedientes_publicos_y_privados(conn):
    crear_expediente(conn,1,"publica")
    crear_expediente(conn,1,"privada")
    assert {x["naturaleza"] for x in listar_expedientes(conn,1)} == {"publica","privada"}


def test_importar_exportar_checklist_csv(tmp_path, conn):
    ruta = tmp_path / "checklist.csv"
    ruta.write_text(
        "fase,requisito,detalle,exigido_en_pliego,fuente\n"
        "oferta,Metodología,Describir método,Sí,Pliego sección 4\n",
        encoding="utf-8-sig")
    eid = crear_expediente(conn, 1, "publica")
    assert importar_requisitos_csv(conn, eid, str(ruta)) == 1
    fila = listar_requisitos(conn, eid)[0]
    assert fila["requisito"] == "Metodología"
    assert fila["exigido_en_pliego"] == 1
    salida = tmp_path / "salida.csv"
    assert exportar_requisitos_csv(conn, eid, str(salida)) == 1
    assert "Metodología" in salida.read_text(encoding="utf-8-sig")


def test_csv_invalido_no_importa_filas(tmp_path, conn):
    ruta = tmp_path / "invalido.csv"
    ruta.write_text("fase,detalle\noferta,Sin nombre\n", encoding="utf-8")
    eid = crear_expediente(conn, 1)
    with pytest.raises(ValueError):
        importar_requisitos_csv(conn, eid, str(ruta))
    assert listar_requisitos(conn, eid) == []


def test_crear_plantilla_csv(tmp_path):
    ruta = tmp_path / "plantilla.csv"
    crear_plantilla_requisitos_csv(str(ruta))
    assert "requisito" in ruta.read_text(encoding="utf-8-sig").splitlines()[0]


def test_documento_y_versiones_se_conservan(conn):
    from core.expedientes_contratacion import (
        crear_documento, listar_documentos, listar_versiones_documento,
        registrar_version_documento,
    )
    eid = crear_expediente(conn, 1, "publica")
    rid = agregar_requisito(conn, eid, "Planos aprobados", fase="preparatoria")
    did = crear_documento(
        conn, eid, "Planos arquitectónicos", "/tmp/planos_v1.pdf",
        fase="preparatoria", tipo="Planos", fecha_documento="2026-12-01",
        fuente="Expediente técnico", requisito_id=rid,
    )
    assert registrar_version_documento(
        conn, did, "/tmp/planos_v2.pdf", "2026-12-08",
        "Revisión técnica", "Se corrigieron cotas",
    ) == 2
    doc = listar_documentos(conn, eid)[0]
    assert doc["id"] == did
    assert doc["numero_version"] == 2
    assert doc["archivo_ruta"] == "/tmp/planos_v2.pdf"
    versiones = listar_versiones_documento(conn, did)
    assert [v["numero_version"] for v in versiones] == [2, 1]
    assert versiones[1]["archivo_ruta"] == "/tmp/planos_v1.pdf"


def test_documento_rechaza_nombre_vacio_y_version_sin_ruta(conn):
    from core.expedientes_contratacion import crear_documento, registrar_version_documento
    eid = crear_expediente(conn, 1)
    with pytest.raises(ValueError):
        crear_documento(conn, eid, "  ")
    did = crear_documento(conn, eid, "Acta", "/tmp/acta.pdf")
    with pytest.raises(ValueError):
        registrar_version_documento(conn, did, "  ")


def test_migracion_documental_es_idempotente_y_cascada(conn):
    from core.expedientes_contratacion import (
        migrar_expedientes_contratacion, crear_documento,
    )
    migrar_expedientes_contratacion(conn)
    eid = crear_expediente(conn, 1, "publica")
    did = crear_documento(conn, eid, "Acta de inicio", "/tmp/acta.pdf")
    assert conn.execute(
        "SELECT COUNT(*) FROM versiones_documento WHERE documento_id=?", (did,)
    ).fetchone()[0] == 1
    conn.execute("DELETE FROM expedientes_contratacion WHERE id=?", (eid,))
    conn.commit()
    assert conn.execute(
        "SELECT COUNT(*) FROM documentos_expediente WHERE id=?", (did,)
    ).fetchone()[0] == 0
    assert conn.execute(
        "SELECT COUNT(*) FROM versiones_documento WHERE documento_id=?", (did,)
    ).fetchone()[0] == 0


def test_archivos_se_copian_a_uploads_y_rutas_son_portables(tmp_path, conn, monkeypatch):
    from core import config
    from core.expedientes_contratacion import (
        crear_documento, almacenar_archivo_documento,
        actualizar_ruta_version_documento, resolver_ruta_archivo_documento,
        registrar_version_documento, listar_documentos,
    )
    monkeypatch.setattr(config, "UPLOADS_DIR", tmp_path / "uploads")
    origen = tmp_path / "planos.pdf"
    origen.write_bytes(b"PDF de prueba")
    eid = crear_expediente(conn, 1, "publica")
    did = crear_documento(conn, eid, "Planos")
    ruta_relativa = almacenar_archivo_documento(eid, did, 1, str(origen))
    actualizar_ruta_version_documento(conn, did, 1, ruta_relativa)
    assert not ruta_relativa.startswith("/")
    destino = resolver_ruta_archivo_documento(ruta_relativa)
    assert destino.is_file()
    assert destino.read_bytes() == b"PDF de prueba"
    origen_v2 = tmp_path / "planos_v2.pdf"
    origen_v2.write_bytes(b"PDF version 2")
    ruta_v2 = almacenar_archivo_documento(eid, did, 2, str(origen_v2))
    assert registrar_version_documento(conn, did, ruta_v2) == 2
    docs = listar_documentos(conn, eid)
    assert docs[0]["archivo_ruta"] == ruta_v2
    assert resolver_ruta_archivo_documento(ruta_relativa).read_bytes() == b"PDF de prueba"


def test_documento_solo_puede_vincular_requisito_del_mismo_expediente(conn):
    from core.expedientes_contratacion import crear_documento, actualizar_documento
    eid1 = crear_expediente(conn, 1, "publica")
    eid2 = crear_expediente(conn, 1, "privada")
    requisito_ajeno = agregar_requisito(conn, eid2, "Requisito de otro expediente")
    with pytest.raises(ValueError):
        crear_documento(conn, eid1, "Documento", requisito_id=requisito_ajeno)
    did = crear_documento(conn, eid1, "Documento")
    with pytest.raises(ValueError):
        actualizar_documento(conn, did, requisito_id=requisito_ajeno)
