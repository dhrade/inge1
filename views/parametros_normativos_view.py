# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Presupuesto Ec (derivado de IngePresupuestos, Marco Sumari)
"""Panel «Parámetros normativos» (Ecuador): SBU, IVA y cargas sociales.

Muestra cada parámetro con su vigencia, fuente y estado (oficial / a confirmar
/ usuario) y deja fijar un valor nuevo desde una fecha. Abajo, una calculadora
de las cargas sobre un salario. La lógica está en `core.normativa_ec`.
"""
from __future__ import annotations

from PySide6.QtCore import QDate, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QComboBox, QDateEdit, QDoubleSpinBox, QFormLayout, QHBoxLayout, QHeaderView,
    QLabel, QLineEdit, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout,
    QWidget,
)

from core import normativa_ec as N
from core.database import get_db
from utils.i18n import tr
from utils.theme import BTN_PRIMARY_SS, SLATE_500

_ESTADOS = {N.OFICIAL: "Oficial", N.A_CONFIRMAR: "A confirmar", N.USUARIO: "Usuario"}
_COLOR = {N.OFICIAL: "#1B7F4B", N.A_CONFIRMAR: "#B45309", N.USUARIO: "#2563EB"}


class ParametrosNormativosForm(QWidget):
    """Tabla de parámetros + formulario para fijar uno + calculadora de cargas."""

    def __init__(self, parent=None, proyecto_id: int | None = None):
        super().__init__(parent)
        self._pid = proyecto_id
        vl = QVBoxLayout(self)
        vl.setContentsMargins(0, 0, 0, 0)
        vl.setSpacing(12)

        self.tabla = QTableWidget(0, 6)
        self.tabla.setHorizontalHeaderLabels([
            tr("Parámetro"), tr("Valor"), tr("Unidad"), tr("Vigente desde"),
            tr("Estado"), tr("Fuente")])
        self.tabla.setEditTriggers(QTableWidget.NoEditTriggers)
        self.tabla.setSelectionBehavior(QTableWidget.SelectRows)
        self.tabla.verticalHeader().setVisible(False)
        h = self.tabla.horizontalHeader()
        h.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        h.setSectionResizeMode(5, QHeaderView.Stretch)
        self.tabla.setMinimumHeight(280)
        vl.addWidget(self.tabla)

        form = QFormLayout()
        self.cmb = QComboBox()
        for clave, (etq, _u) in N.CLAVES.items():
            self.cmb.addItem(tr(etq), clave)
        self.spin = QDoubleSpinBox()
        self.spin.setDecimals(4)
        self.spin.setRange(0, 1_000_000)
        self.fecha = QDateEdit(QDate.currentDate())
        self.fecha.setCalendarPopup(True)
        self.fecha.setDisplayFormat("yyyy-MM-dd")
        self.fuente = QLineEdit()
        self.fuente.setPlaceholderText(tr("Acuerdo, decreto o resolución que respalda el valor"))
        form.addRow(tr("Parámetro:"), self.cmb)
        form.addRow(tr("Nuevo valor:"), self.spin)
        form.addRow(tr("Vigente desde:"), self.fecha)
        form.addRow(tr("Fuente:"), self.fuente)
        vl.addLayout(form)

        fila = QHBoxLayout()
        self.lbl_estado = QLabel("")
        self.lbl_estado.setStyleSheet(f"color:{SLATE_500}; font-size:11px;")
        fila.addWidget(self.lbl_estado, 1)
        btn = QPushButton(tr("Guardar valor"))
        btn.setStyleSheet(BTN_PRIMARY_SS)
        btn.setCursor(Qt.PointingHandCursor)
        btn.clicked.connect(self._guardar)
        fila.addWidget(btn)
        vl.addLayout(fila)

        calc = QFormLayout()
        self.sal = QDoubleSpinBox()
        self.sal.setDecimals(2)
        self.sal.setRange(0, 1_000_000)
        self.sal.valueChanged.connect(self._calcular)
        self.lbl_calc = QLabel("")
        self.lbl_calc.setWordWrap(True)
        calc.addRow(tr("Salario mensual de ejemplo:"), self.sal)
        calc.addRow(tr("Cargas sociales:"), self.lbl_calc)
        vl.addLayout(calc)

        self.cmb.currentIndexChanged.connect(self._al_elegir)
        self.recargar()
        self._al_elegir()

    # ── datos ──────────────────────────────────────────────────────────
    def _fecha(self) -> str:
        return QDate.currentDate().toString("yyyy-MM-dd")

    def recargar(self):
        conn = get_db()
        try:
            filas = N.resumen(conn, self._fecha(), self._pid)
        finally:
            conn.close()
        self.tabla.setRowCount(len(filas))
        for i, f in enumerate(filas):
            celdas = [tr(f['etiqueta']), f"{f['valor']:g}", tr(f['unidad']),
                      f['vigente_desde'], tr(_ESTADOS.get(f['estado'], f['estado'])),
                      f['fuente'] + (f" — {f['nota']}" if f['nota'] else "")]
            for j, txt in enumerate(celdas):
                it = QTableWidgetItem(txt)
                if j == 4:
                    it.setForeground(QColor(_COLOR.get(f['estado'], "#000")))
                self.tabla.setItem(i, j, it)
        self._calcular()

    def _al_elegir(self):
        conn = get_db()
        try:
            self.spin.setValue(N.valor(conn, self.cmb.currentData(), None, self._pid))
        finally:
            conn.close()

    def _guardar(self):
        clave = self.cmb.currentData()
        conn = get_db()
        try:
            if self._pid is not None and clave in N.CLAVES_POR_PROYECTO:
                N.fijar_en_proyecto(conn, self._pid, clave, self.spin.value())
            else:
                N.fijar(conn, clave, self.spin.value(),
                        self.fecha.date().toString("yyyy-MM-dd"), self.fuente.text().strip())
        except (ValueError, KeyError) as e:
            self.lbl_estado.setText(str(e))
            return
        finally:
            conn.close()
        self.lbl_estado.setText("✓  " + tr("Valor guardado."))
        self.recargar()

    def _calcular(self):
        if self.sal.value() <= 0:
            self.lbl_calc.setText("")
            return
        conn = get_db()
        try:
            r = N.cargas_sociales(conn, self.sal.value(), self._fecha(), self._pid)
        finally:
            conn.close()
        self.lbl_calc.setText(
            f"{r['total_usd']:,.2f} ({r['total_pct']:.2f} %)  ·  "
            + tr("Costo mensual") + f": {r['costo_mensual']:,.2f}")
