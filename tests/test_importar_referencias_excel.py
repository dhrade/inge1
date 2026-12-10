"""Pruebas de importación de precios y APU referenciales desde Excel."""
import sqlite3

from openpyxl import Workbook

from core.fuentes_precios import migrar_fuentes_precios
from core.importar_referencias_excel import (
    analizar_excel, crear_plantilla_excel, importar_analisis,
    migrar_referencias_apu,
)


def _libro(path, *, precio="10,50", unidad="saco", fecha="2026-11-01"):
    wb = Workbook()
    ws = wb.active
    ws.title = "PRECIOS"
    from core.importar_referencias_excel import HOJAS
    for name, headers in HOJAS.items():
        sheet = ws if name == "PRECIOS" else wb.create_sheet(name)
        sheet.append(headers)
    ws.append([
        "Cámara de Construcción", "gremial", "Cámara Guayas", "", "Guayas",
        "MAT-01", "MAT", "Cemento Portland GU", unidad, precio, "USD",
        "Guayaquil", "Guayas", "2026-10-30", fecha, "", "", "SI", "",
        "Tipo GU", "Marca X", "Proveedor X", "referencial", "pendiente",
        "lista.pdf", "4", "Importado para referencia",
    ])
    apu = wb["APU"]
    apu.append([
        "APU-001", "Hormigón simple f'c 210", "m3", 8,
        "CAMICON", "gremial", "CAMICON", "", "Nacional",
        "Guayaquil", "Guayas", "2026-10-01", "2026-11-01",
        "", "", "pendiente", "manual.pdf", "15", "",
    ])
    wb["APU_DETALLE"].append([
        "APU-001", "MAT", "MAT-01", "Cemento Portland GU", "saco",
        7.5, 1, 10.5, "Dosificación de referencia",
    ])
    wb.save(path)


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
        INSERT INTO recursos(id,codigo,descripcion,tipo,unidad,precio)
        VALUES (1,'MAT-01','Cemento Portland GU','MAT','saco',8.50);
    """)
    migrar_fuentes_precios(conn)
    migrar_referencias_apu(conn)
    return conn


def test_plantilla_crea_tres_hojas_y_cabeceras(tmp_path):
    path = tmp_path / "plantilla.xlsx"
    crear_plantilla_excel(str(path))
    from openpyxl import load_workbook
    wb = load_workbook(path, read_only=True, data_only=True)
    assert wb.sheetnames == ["PRECIOS", "APU", "APU_DETALLE"]
    assert wb["PRECIOS"]["A1"].value == "Fuente"
    assert wb["APU"]["A1"].value == "Codigo_APU"
    assert wb["APU_DETALLE"]["A1"].value == "Codigo_APU"
    wb.close()


def test_analisis_valida_y_parsea_precios_y_apu(tmp_path):
    path = tmp_path / "datos.xlsx"
    _libro(path)
    data = analizar_excel(str(path))
    assert data["resumen"] == {"precios": 1, "apus": 1, "detalles": 1, "errores": 0}
    assert data["precios"][0]["precio"] == 10.5
    assert data["precios"][0]["iva"] is True
    assert data["apus"][0]["codigo"] == "APU-001"
    assert data["detalles"][0]["cantidad"] == 7.5


def test_importa_como_referencias_y_no_modifica_catalogo_activo(tmp_path):
    path = tmp_path / "datos.xlsx"
    _libro(path)
    data = analizar_excel(str(path))
    conn = _db()
    result = importar_analisis(conn, data)
    conn.commit()
    assert result == {"precios": 1, "apus": 1, "detalles": 1, "errores": 0}
    assert conn.execute("SELECT precio FROM recursos WHERE id=1").fetchone()[0] == 8.50
    ref = conn.execute("SELECT recurso_id,precio,estado_validacion FROM precios_referencia").fetchone()
    assert tuple(ref) == (1, 10.5, "pendiente")
    apu = conn.execute("SELECT codigo,descripcion FROM apus_referencia").fetchone()
    assert tuple(apu) == ("APU-001", "Hormigón simple f'c 210")
    det = conn.execute("SELECT recurso_id,cantidad,precio_referencial FROM apus_referencia_detalle").fetchone()
    assert tuple(det) == (1, 7.5, 10.5)
    conn.close()


def test_filas_invalidas_se_informan_y_no_se_importan(tmp_path):
    path = tmp_path / "datos.xlsx"
    _libro(path, precio="precio-desconocido", fecha="ayer")
    data = analizar_excel(str(path))
    assert data["resumen"]["precios"] == 0
    assert data["resumen"]["apus"] == 1
    assert data["resumen"]["detalles"] == 1
    assert any("PRECIOS fila 2" in e for e in data["errores"])


def test_detalle_sin_apu_definido_es_error(tmp_path):
    path = tmp_path / "datos.xlsx"
    _libro(path)
    from openpyxl import load_workbook
    wb = load_workbook(path)
    wb["APU_DETALLE"]["A2"] = "NO-EXISTE"
    wb.save(path)
    data = analizar_excel(str(path))
    assert data["resumen"]["detalles"] == 0
    assert any("no está definido" in e for e in data["errores"])
