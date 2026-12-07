# SPDX-License-Identifier: GPL-3.0-or-later
"""Registro histórico de cambios de precio del catálogo de recursos."""
from __future__ import annotations


def registrar_precio(conn, recurso_id: int, *, precio: float,
                     fuente: str = "", fecha: str = "", origen: str = "",
                     precio_anterior: float | None = None,
                     observacion: str = "") -> None:
    """Añade una fila histórica; nunca modifica ni elimina registros anteriores."""
    r = conn.execute(
        "SELECT codigo, descripcion, fuente_precio, fecha_precio "
        "FROM recursos WHERE id=?", (recurso_id,)
    ).fetchone()
    if not r:
        return
    conn.execute(
        "INSERT INTO recursos_precios_historial "
        "(recurso_id, codigo, descripcion, precio_anterior, precio, "
        "fuente_precio, fecha_precio, origen, observacion) "
        "VALUES (?,?,?,?,?,?,?,?,?)",
        (recurso_id, r["codigo"] or "", r["descripcion"] or "",
         precio_anterior, float(precio), fuente or r["fuente_precio"] or "",
         fecha or r["fecha_precio"] or "", origen, observacion)
    )
