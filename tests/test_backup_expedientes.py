# SPDX-License-Identifier: GPL-3.0-or-later
"""Los respaldos de BD incluyen el paquete de documentos de expedientes."""
import sqlite3
import zipfile

from core import backup


def test_backup_incluye_documentos_y_refresca_zip_diario(tmp_path, monkeypatch):
    db = tmp_path / "presupuestos.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE prueba (id INTEGER PRIMARY KEY, valor TEXT)")
    con.execute("INSERT INTO prueba(valor) VALUES ('ok')")
    con.commit()
    con.close()

    uploads = tmp_path / "uploads"
    carpeta = uploads / "expedientes" / "3" / "8" / "v1"
    carpeta.mkdir(parents=True)
    (carpeta / "acta.pdf").write_bytes(b"acta v1")

    monkeypatch.setattr(backup, "DB_PATH", db)
    monkeypatch.setattr(backup, "BACKUPS_DIR", tmp_path / "backups")
    monkeypatch.setattr(backup, "UPLOADS_DIR", uploads)

    generado = backup.crear_backup("manual")
    assert generado is not None and generado.is_file()
    paquete = generado.with_name(generado.stem + ".uploads.zip")
    assert paquete.is_file()
    with zipfile.ZipFile(paquete) as zf:
        assert "expedientes/3/8/v1/acta.pdf" in zf.namelist()
        assert zf.read("expedientes/3/8/v1/acta.pdf") == b"acta v1"

    # El respaldo diario ya existe, pero el ZIP debe refrescarse si se añaden
    # documentos más tarde durante el mismo día.
    diario = backup.crear_backup("daily")
    assert diario is not None
    nuevo = uploads / "expedientes" / "3" / "8" / "v2"
    nuevo.mkdir(parents=True)
    (nuevo / "acta.pdf").write_bytes(b"acta v2")
    assert backup.crear_backup("daily") is None
    paquete_diario = diario.with_name(diario.stem + ".uploads.zip")
    with zipfile.ZipFile(paquete_diario) as zf:
        assert zf.read("expedientes/3/8/v2/acta.pdf") == b"acta v2"
