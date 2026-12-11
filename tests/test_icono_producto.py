"""Pruebas de los formatos de icono de Presupuesto Ec."""
from scripts.crear_iconos_producto import generar_iconos


def test_genera_png_ico_e_icns(tmp_path):
    png, ico, icns = generar_iconos(tmp_path)
    assert png.exists() and png.stat().st_size > 1000
    assert ico.exists() and ico.stat().st_size > 1000
    raw = icns.read_bytes()
    assert raw[:4] == b"icns"
    assert int.from_bytes(raw[4:8], "big") == len(raw)
