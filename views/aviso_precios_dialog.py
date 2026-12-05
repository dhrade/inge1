# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Marco Sumari
# This file is part of IngePresupuestos — https://ingepresupuestos.com
# Software libre bajo la GNU GPL v3 o posterior. Ver el archivo LICENSE.
"""Aviso de precios de la biblioteca al traer ACU a un proyecto en otra moneda.

Los precios de la biblioteca están en la moneda en que el usuario los cargó
(`config.moneda_biblioteca`). En un proyecto con otra moneda se ofrece traer
solo la estructura: los rendimientos y las cantidades sirven en cualquier
moneda; los precios no.
"""
from __future__ import annotations

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QCheckBox, QMessageBox

from utils.i18n import tr
from core.config import MONEDA_FALLBACK, moneda_biblioteca

CON_PRECIOS = 'con_precios'
SOLO_ESTRUCTURA = 'solo_estructura'

_QS_CLAVE = "avisos/precios_referencia_peru"   # clave histórica de QSettings


def moneda_de_proyecto(pid: int) -> str:
    from core.database import get_db
    conn = get_db()
    try:
        row = conn.execute(
            "SELECT moneda FROM proyectos WHERE id=?", (pid,)).fetchone()
    finally:
        conn.close()
    return (row['moneda'] if row else None) or MONEDA_FALLBACK


def preguntar_precios(parent, moneda: str) -> str | None:
    """CON_PRECIOS, SOLO_ESTRUCTURA o None (cancelar).

    En la moneda de la biblioteca no pregunta nada. Si el usuario marcó
    «No volver a preguntar», devuelve la opción que eligió aquella vez."""
    if (moneda or MONEDA_FALLBACK) == moneda_biblioteca():
        return CON_PRECIOS
    qs = QSettings("ingePresupuestos", "avisos")
    recordada = qs.value(_QS_CLAVE, "")
    if recordada in (CON_PRECIOS, SOLO_ESTRUCTURA):
        return recordada

    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Warning)
    box.setWindowTitle(tr("Precios de la biblioteca"))
    box.setText(tr(
        "<b>Los ACU de la biblioteca traen precios en otra moneda.</b>"))
    box.setInformativeText(tr(
        "Este proyecto está en {moneda}. Los rendimientos y las cantidades "
        "sirven en cualquier país; los precios no.<br><br>"
        "<b>Solo la estructura</b> trae rendimientos y cantidades, y cada "
        "insumo toma el precio que ya tiene en este proyecto (o 0 si es "
        "nuevo). Después puedes cargar tus precios en la pestaña Insumos o "
        "importar tu propio catálogo de insumos.").format(moneda=moneda))
    b_estr = box.addButton(tr("Solo la estructura"), QMessageBox.AcceptRole)
    b_con = box.addButton(tr("Con los precios de la biblioteca"), QMessageBox.AcceptRole)
    box.addButton(tr("Cancelar"), QMessageBox.RejectRole)
    box.setDefaultButton(b_estr)
    chk = QCheckBox(tr("No volver a preguntar"))
    box.setCheckBox(chk)
    box.exec()

    pulsado = box.clickedButton()
    if pulsado is b_estr:
        eleccion = SOLO_ESTRUCTURA
    elif pulsado is b_con:
        eleccion = CON_PRECIOS
    else:
        return None
    if chk.isChecked():
        qs.setValue(_QS_CLAVE, eleccion)
    return eleccion
