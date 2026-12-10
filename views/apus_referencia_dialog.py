# SPDX-License-Identifier: GPL-3.0-or-later
"""Consulta de APU externos importados como referencias."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton,
    QTableWidget, QTableWidgetItem, QVBoxLayout,
)

from core.database import get_db


class APUReferencialesDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Biblioteca de APU referenciales")
        self.setMinimumSize(1000, 650)
        root = QVBoxLayout(self)
        root.addWidget(QLabel(
            "APU externos importados. Son referencias de consulta: no forman parte "
            "de la biblioteca de APU activa ni actualizan presupuestos."
        ))
        filtros = QHBoxLayout()
        self.buscar = QLineEdit()
        self.buscar.setPlaceholderText("Buscar por código, descripción, fuente o ciudad…")
        self.buscar.textChanged.connect(self._cargar)
        filtros.addWidget(self.buscar, 1)
        self.btn_actualizar = QPushButton("Actualizar")
        self.btn_actualizar.clicked.connect(self._cargar)
        filtros.addWidget(self.btn_actualizar)
        root.addLayout(filtros)

        self.tabla = QTableWidget(0, 7)
        self.tabla.setHorizontalHeaderLabels(
            ["Código", "Descripción", "Unidad", "Rendimiento", "Fuente", "Ciudad / provincia", "Estado"]
        )
        self.tabla.setSelectionBehavior(QTableWidget.SelectRows)
        self.tabla.setSelectionMode(QTableWidget.SingleSelection)
        self.tabla.setEditTriggers(QTableWidget.NoEditTriggers)
        self.tabla.horizontalHeader().setStretchLastSection(True)
        self.tabla.itemSelectionChanged.connect(self._detalle)
        root.addWidget(self.tabla, 3)

        root.addWidget(QLabel("Desglose de recursos del APU seleccionado"))
        self.detalles = QTableWidget(0, 7)
        self.detalles.setHorizontalHeaderLabels(
            ["Tipo", "Código recurso", "Descripción", "Unidad", "Cantidad", "Cuadrilla", "Precio referencial"]
        )
        self.detalles.setEditTriggers(QTableWidget.NoEditTriggers)
        self.detalles.horizontalHeader().setStretchLastSection(True)
        root.addWidget(self.detalles, 2)

        cerrar = QPushButton("Cerrar")
        cerrar.clicked.connect(self.accept)
        root.addWidget(cerrar, alignment=Qt.AlignRight)
        self._cargar()

    def _cargar(self):
        termino = self.buscar.text().strip()
        conn = get_db()
        try:
            sql = """SELECT a.*, f.nombre AS fuente_nombre
                     FROM apus_referencia a
                     LEFT JOIN fuentes_precios f ON f.id=a.fuente_id"""
            args = []
            if termino:
                sql += """ WHERE a.codigo LIKE ? OR a.descripcion LIKE ?
                           OR f.nombre LIKE ? OR a.ciudad LIKE ? OR a.provincia LIKE ?"""
                args = [f"%{termino}%"] * 5
            sql += " ORDER BY a.fecha_consulta DESC, a.codigo"
            filas = conn.execute(sql, args).fetchall()
        finally:
            conn.close()
        self.tabla.setRowCount(len(filas))
        for i, r in enumerate(filas):
            geo = " / ".join(x for x in (r["ciudad"], r["provincia"]) if x) or "—"
            valores = (
                r["codigo"], r["descripcion"], r["unidad"],
                "" if r["rendimiento"] is None else f"{float(r['rendimiento']):,.4f}",
                r["fuente_nombre"] or "—", geo, r["estado_validacion"],
            )
            for j, valor in enumerate(valores):
                item = QTableWidgetItem(str(valor or "—"))
                if j == 0:
                    item.setData(Qt.UserRole, r["id"])
                self.tabla.setItem(i, j, item)
        self.tabla.resizeColumnsToContents()
        self.detalles.setRowCount(0)
        if self.tabla.rowCount():
            self.tabla.selectRow(0)

    def _detalle(self):
        fila = self.tabla.currentRow()
        item = self.tabla.item(fila, 0) if fila >= 0 else None
        apu_id = item.data(Qt.UserRole) if item else None
        if not apu_id:
            self.detalles.setRowCount(0)
            return
        conn = get_db()
        try:
            filas = conn.execute(
                """SELECT tipo_recurso,codigo_recurso,descripcion_recurso,unidad,
                          cantidad,cuadrilla,precio_referencial
                   FROM apus_referencia_detalle WHERE apu_referencia_id=? ORDER BY id""",
                (apu_id,),
            ).fetchall()
        finally:
            conn.close()
        self.detalles.setRowCount(len(filas))
        for i, r in enumerate(filas):
            valores = (
                r["tipo_recurso"], r["codigo_recurso"], r["descripcion_recurso"],
                r["unidad"], f"{float(r['cantidad']):,.4f}",
                "" if r["cuadrilla"] is None else f"{float(r['cuadrilla']):,.4f}",
                "" if r["precio_referencial"] is None else f"USD {float(r['precio_referencial']):,.4f}",
            )
            for j, valor in enumerate(valores):
                self.detalles.setItem(i, j, QTableWidgetItem(str(valor or "—")))
        self.detalles.resizeColumnsToContents()
