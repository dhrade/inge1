import sqlite3
import pytest

from core.fuentes_precios import migrar_fuentes_precios
from core.fuentes_ecuador import migrar_fuentes_ecuador, importar_indices_ipco, leer_indices_ipco_csv


def db():
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    migrar_fuentes_precios(c)
    migrar_fuentes_ecuador(c)
    return c


def test_migracion_registra_fuentes_ecuador_sin_precargar_precios():
    c = db()
    assert c.execute("SELECT COUNT(*) FROM fuentes_precios").fetchone()[0] >= 6
    assert c.execute("SELECT COUNT(*) FROM indices_ipco").fetchone()[0] == 0
    assert c.execute("SELECT COUNT(*) FROM precios_referencia").fetchone()[0] == 0


def test_importa_indices_separados_de_precios_y_actualiza_sin_duplicar():
    c = db()
    fuente = c.execute(
        "SELECT id FROM fuentes_precios WHERE nombre LIKE 'INEC - Índice%'"
    ).fetchone()[0]
    filas = [{"codigo_serie": "IPCO-001", "denominacion": "Acero",
              "periodo": "2026-10", "nivel_geografico": "Guayas",
              "indice": "292,08"}]
    assert importar_indices_ipco(c, filas, fuente_id=fuente,
                                 documento_ref="Boletín octubre 2026") == 1
    assert importar_indices_ipco(c, filas, fuente_id=fuente) == 1
    assert c.execute("SELECT COUNT(*) FROM indices_ipco").fetchone()[0] == 1
    assert c.execute("SELECT indice FROM indices_ipco").fetchone()[0] == 292.08
    assert c.execute("SELECT COUNT(*) FROM precios_referencia").fetchone()[0] == 0


def test_rechaza_duplicados_y_datos_no_validos():
    c = db()
    row = {"codigo": "A", "denominacion": "Cemento", "periodo": "2026-10",
           "nivel": "NAC.", "indice": 100}
    with pytest.raises(ValueError, match="duplicado"):
        importar_indices_ipco(c, [row, row])
    with pytest.raises(ValueError):
        importar_indices_ipco(c, [{**row, "indice": -1}])


def test_lee_csv_ipco_con_columnas_estandar(tmp_path):
    p = tmp_path / "ipco.csv"
    p.write_text("codigo_serie;denominacion;periodo;nivel_geografico;indice\n"
                 "IPCO-1;Acero;2026-10;Guayas;292,08\n", encoding="utf-8")
    filas = leer_indices_ipco_csv(str(p))
    assert filas[0]["codigo_serie"] == "IPCO-1"
    assert filas[0]["indice"] == "292,08"
