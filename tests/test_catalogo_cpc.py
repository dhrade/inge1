"""CPC opcional y relación muchos-a-muchos con rubros de obra."""
import sqlite3
import pytest
from core.catalogo_cpc import (
    migrar_catalogo_cpc, guardar_codigo_cpc, asociar_rubro_cpc,
    quitar_rubro_cpc, listar_cpc_de_rubro, listar_codigos_cpc,
    importar_catalogo_cpc, leer_archivo_catalogo_cpc,
)

def db():
    c=sqlite3.connect(":memory:")
    c.row_factory=sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    c.execute("CREATE TABLE biblioteca_cu(id INTEGER PRIMARY KEY,descripcion TEXT,unidad TEXT)")
    c.execute("INSERT INTO biblioteca_cu VALUES(1,'Excavación de zanja','m3')")
    c.execute("INSERT INTO biblioteca_cu VALUES(2,'Limpieza manual','m2')")
    migrar_catalogo_cpc(c)
    return c

def test_rubro_puede_existir_sin_codigo_cpc():
    c=db()
    assert c.execute("SELECT COUNT(*) FROM biblioteca_cu_cpc").fetchone()[0]==0
    assert c.execute("SELECT COUNT(*) FROM biblioteca_cu").fetchone()[0]==2

def test_un_rubro_admite_varios_codigos_y_se_pueden_quitar():
    c=db()
    a=guardar_codigo_cpc(c,"COD-A","Descripción A")
    b=guardar_codigo_cpc(c,"COD-B","Descripción B")
    asociar_rubro_cpc(c,1,a)
    asociar_rubro_cpc(c,1,b,"Solo aplica a determinado procedimiento")
    assert {x["codigo"] for x in listar_cpc_de_rubro(c,1)}=={"COD-A","COD-B"}
    quitar_rubro_cpc(c,1,a)
    assert [x["codigo"] for x in listar_cpc_de_rubro(c,1)]==["COD-B"]

def test_importacion_actualiza_catalogo_sin_borrar_codigos_anteriores():
    c=db()
    guardar_codigo_cpc(c,"COD-A","Nombre antiguo")
    n=importar_catalogo_cpc(c,[{"codigo":"COD-A","descripcion":"Nombre nuevo"},{"codigo":"COD-C","descripcion":"Otro"}],version_catalogo="v2026",fuente="Archivo oficial")
    assert n==2
    rows={x["codigo"]:x for x in listar_codigos_cpc(c)}
    assert rows["COD-A"]["descripcion"]=="Nombre nuevo"
    assert rows["COD-A"]["version_catalogo"]=="v2026"
    assert "COD-C" in rows

def test_no_permite_asociar_codigo_inexistente_o_rubro_inexistente():
    c=db()
    a=guardar_codigo_cpc(c,"COD-A","Descripción")
    with pytest.raises(ValueError): asociar_rubro_cpc(c,999,a)
    with pytest.raises(ValueError): asociar_rubro_cpc(c,1,999)

def test_lee_catalogo_csv_con_encabezados_en_espanol(tmp_path):
    archivo=tmp_path/"cpc.csv"
    archivo.write_text("codigo;descripcion;nivel;codigo_padre\n1234;Obras de construcción;4;12\n",encoding="utf-8")
    filas=leer_archivo_catalogo_cpc(str(archivo))
    assert filas==[{"codigo":"1234","descripcion":"Obras de construcción","nivel":"4","codigo_padre":"12"}]

def test_importacion_rechaza_archivo_sin_columnas_cpc(tmp_path):
    archivo=tmp_path/"incorrecto.csv"
    archivo.write_text("producto;detalle\n1;algo\n",encoding="utf-8")
    with pytest.raises(ValueError): leer_archivo_catalogo_cpc(str(archivo))

def test_importacion_rechaza_codigos_duplicados_sin_parcialidad():
    conn=db()
    with pytest.raises(ValueError):
        importar_catalogo_cpc(conn,[
            {"codigo":"DUP","descripcion":"Primera"},
            {"codigo":"DUP","descripcion":"Segunda"},
        ])
    assert conn.execute("SELECT COUNT(*) FROM catalogo_cpc").fetchone()[0]==0
