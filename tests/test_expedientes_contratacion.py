import sqlite3
import pytest
from core.expedientes_contratacion import (
    migrar_expedientes_contratacion, crear_expediente, listar_expedientes,
    guardar_expediente, agregar_requisito, listar_requisitos,
    actualizar_requisito, eliminar_requisito,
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
