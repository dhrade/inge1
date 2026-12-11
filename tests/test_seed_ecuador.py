"""Pruebas de la base inicial ecuatoriana."""
import core.database as db
from scripts.crear_seed_ecuador import sembrar_catalogo


def test_seed_incluye_catalogos_independientes_y_apu(tmp_path, monkeypatch):
    destino = tmp_path / "seed-test.db"
    monkeypatch.setattr(db, "DB_PATH", destino)
    db.init_db()
    conn = db.get_db()
    resumen = sembrar_catalogo(conn)
    conn.commit()

    assert resumen == {
        "mano_obra": 16, "materiales": 8, "equipos": 4,
        "apus": 7, "componentes_apu": 30,
    }
    assert conn.execute("SELECT COUNT(*) FROM catalogo_mano_obra").fetchone()[0] == 16
    assert conn.execute("SELECT COUNT(*) FROM catalogo_materiales").fetchone()[0] == 8
    assert conn.execute("SELECT COUNT(*) FROM catalogo_equipos").fetchone()[0] == 4
    assert conn.execute("SELECT COUNT(*) FROM biblioteca_cu").fetchone()[0] == 7
    assert conn.execute("SELECT COUNT(*) FROM biblioteca_acu_items").fetchone()[0] == 30

    salario = conn.execute(
        """SELECT salario_mensual, salario_hora, cargas_sociales_pct
           FROM catalogo_mano_obra
           WHERE codigo='MO-ALB'"""
    ).fetchone()
    assert salario["salario_mensual"] == 500.98
    assert salario["salario_hora"] is None
    assert salario["cargas_sociales_pct"] is None

    # No se inventan precios para materiales ni equipos.
    assert conn.execute(
        "SELECT COUNT(*) FROM recursos WHERE tipo IN ('MAT','EQ') AND precio=0"
    ).fetchone()[0] == 12
    assert conn.execute(
        "SELECT COUNT(*) FROM biblioteca_cu WHERE costo_unitario=0"
    ).fetchone()[0] == 7
    conn.close()
