# SPDX-License-Identifier: GPL-3.0-or-later
"""Consulta y registro manual de precios referenciales por recurso."""
from __future__ import annotations

from datetime import date

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout,
    QLabel, QLineEdit, QMessageBox, QPushButton, QTableWidget,
    QTableWidgetItem, QVBoxLayout,
)

from core.database import get_db
from core.fuentes_precios import (
    aplicar_referencia, guardar_fuente, listar_referencias, registrar_referencia,
)


class PreciosReferenciaDialog(QDialog):
    """Registra observaciones de mercado sin alterar el precio del catálogo."""

    TIPOS_FUENTE = (
        ("oficial", "Oficial / entidad pública"),
        ("gremial", "Cámara o gremio"),
        ("publicacion", "Revista / publicación"),
        ("proveedor", "Proveedor"),
        ("cotizacion", "Cotización"),
        ("academia", "Universidad / estudio"),
        ("otro", "Otra fuente"),
    )

    def __init__(self, parent=None, recurso_id: int | None = None):
        super().__init__(parent)
        self.recurso_id = recurso_id
        self.setWindowTitle("Precios referenciales y fuentes")
        self.setMinimumSize(900, 560)
        self._build()
        self._cargar_recurso()
        self._cargar_referencias()

    def _build(self):
        root = QVBoxLayout(self)
        self.lbl_recurso = QLabel("Recurso")
        self.lbl_recurso.setStyleSheet("font-weight:600;")
        root.addWidget(self.lbl_recurso)

        self.tabla = QTableWidget(0, 7)
        self.tabla.setHorizontalHeaderLabels(
            ["Fecha consulta", "Fuente", "Ciudad / provincia", "Precio", "Unidad", "Estado", "Vigencia"]
        )
        self.tabla.setSelectionBehavior(QTableWidget.SelectRows)
        self.tabla.setSelectionMode(QTableWidget.SingleSelection)
        self.tabla.setEditTriggers(QTableWidget.NoEditTriggers)
        self.tabla.horizontalHeader().setStretchLastSection(True)
        root.addWidget(self.tabla, 1)

        form = QFormLayout()
        self.inp_fuente = QLineEdit()
        self.inp_fuente.setPlaceholderText("Ej. Cámara de la Construcción de Guayaquil")
        form.addRow("Nombre de la fuente:", self.inp_fuente)

        self.cmb_tipo = QComboBox()
        for key, label in self.TIPOS_FUENTE:
            self.cmb_tipo.addItem(label, key)
        form.addRow("Tipo de fuente:", self.cmb_tipo)

        self.inp_institucion = QLineEdit()
        form.addRow("Institución:", self.inp_institucion)
        self.inp_url = QLineEdit()
        self.inp_url.setPlaceholderText("Enlace de consulta o documento")
        form.addRow("URL / referencia:", self.inp_url)

        self.inp_ciudad = QLineEdit()
        self.inp_ciudad.setPlaceholderText("Guayaquil")
        form.addRow("Ciudad:", self.inp_ciudad)
        self.inp_provincia = QLineEdit()
        self.inp_provincia.setPlaceholderText("Guayas")
        form.addRow("Provincia:", self.inp_provincia)

        self.inp_precio = QLineEdit()
        self.inp_precio.setPlaceholderText("0.00")
        form.addRow("Precio referencial (USD):", self.inp_precio)
        self.inp_unidad = QLineEdit()
        form.addRow("Unidad:", self.inp_unidad)

        self.inp_fecha_pub = QLineEdit()
        self.inp_fecha_pub.setPlaceholderText("AAAA-MM-DD (opcional)")
        form.addRow("Fecha de publicación:", self.inp_fecha_pub)
        self.inp_fecha_consulta = QLineEdit(date.today().isoformat())
        form.addRow("Fecha de consulta:", self.inp_fecha_consulta)
        self.inp_vigencia_desde = QLineEdit()
        self.inp_vigencia_desde.setPlaceholderText("AAAA-MM-DD (opcional)")
        form.addRow("Vigencia desde:", self.inp_vigencia_desde)
        self.inp_vigencia_hasta = QLineEdit()
        self.inp_vigencia_hasta.setPlaceholderText("AAAA-MM-DD (opcional)")
        form.addRow("Vigencia hasta:", self.inp_vigencia_hasta)

        self.cmb_estado = QComboBox()
        self.cmb_estado.addItem("Pendiente de verificación", "pendiente")
        self.cmb_estado.addItem("Verificado por el usuario", "validado")
        form.addRow("Verificación:", self.cmb_estado)

        self.cmb_iva = QComboBox()
        self.cmb_iva.addItem("No especificado", None)
        self.cmb_iva.addItem("Incluye IVA", True)
        self.cmb_iva.addItem("No incluye IVA", False)
        form.addRow("IVA:", self.cmb_iva)

        self.inp_especificacion = QLineEdit()
        form.addRow("Especificación:", self.inp_especificacion)
        self.inp_proveedor = QLineEdit()
        form.addRow("Proveedor:", self.inp_proveedor)
        self.inp_documento = QLineEdit()
        self.inp_documento.setPlaceholderText("Nombre del archivo, URL o referencia")
        form.addRow("Documento respaldo:", self.inp_documento)
        self.inp_pagina = QLineEdit()
        form.addRow("Página / sección:", self.inp_pagina)

        root.addLayout(form)
        acciones = QHBoxLayout()
        self.btn_guardar = QPushButton("Registrar referencia")
        self.btn_guardar.clicked.connect(self._guardar)
        acciones.addWidget(self.btn_guardar)
        self.btn_aplicar = QPushButton("Aplicar al catálogo…")
        self.btn_aplicar.clicked.connect(self._aplicar)
        acciones.addWidget(self.btn_aplicar)
        acciones.addStretch(1)
        root.addLayout(acciones)

        botones = QDialogButtonBox(QDialogButtonBox.Close)
        botones.rejected.connect(self.reject)
        botones.accepted.connect(self.accept)
        botones.button(QDialogButtonBox.Close).clicked.connect(self.accept)
        root.addWidget(botones)

    def _cargar_recurso(self):
        if self.recurso_id is None:
            self.lbl_recurso.setText("Registro de precio no vinculado a un recurso")
            return
        conn = get_db()
        try:
            r = conn.execute(
                "SELECT codigo,descripcion,unidad,precio FROM recursos WHERE id=?",
                (self.recurso_id,)
            ).fetchone()
        finally:
            conn.close()
        if not r:
            QMessageBox.warning(self, "Recurso", "El recurso ya no existe.")
            self.reject()
            return
        self.recurso = dict(r)
        self.lbl_recurso.setText(
            f"{r['codigo'] or 'Sin código'} · {r['descripcion']} · "
            f"Unidad: {r['unidad'] or '—'} · Precio activo: USD {float(r['precio'] or 0):,.4f}"
        )
        self.inp_unidad.setText(r["unidad"] or "")

    def _cargar_referencias(self):
        conn = get_db()
        try:
            filas = listar_referencias(conn, recurso_id=self.recurso_id,
                                       limite=500) if self.recurso_id is not None else []
        finally:
            conn.close()
        self.tabla.setRowCount(len(filas))
        for i, r in enumerate(filas):
            fuente = r["fuente_nombre"] or r["tipo_precio"] or "—"
            geo = " / ".join(x for x in (r["ciudad"], r["provincia"]) if x) or "—"
            vigencia = "–".join(x for x in (r["vigencia_desde"], r["vigencia_hasta"]) if x) or "Sin especificar"
            valores = (
                r["fecha_consulta"], fuente, geo, f"USD {float(r['precio']):,.4f}",
                r["unidad"], r["estado_validacion"], vigencia,
            )
            for j, valor in enumerate(valores):
                item = QTableWidgetItem(str(valor or "—"))
                if j == 0:
                    item.setData(Qt.UserRole, r["id"])
                self.tabla.setItem(i, j, item)
        self.tabla.resizeColumnsToContents()

    def _guardar(self):
        try:
            precio = float(self.inp_precio.text().strip().replace(",", "."))
            conn = get_db()
            try:
                ambito = self.inp_provincia.text().strip()
                fuente_id = guardar_fuente(
                    conn, nombre=self.inp_fuente.text(),
                    tipo=self.cmb_tipo.currentData(),
                    institucion=self.inp_institucion.text(),
                    url=self.inp_url.text(),
                    ambito_geografico=ambito,
                )
                registrar_referencia(
                    conn, recurso_id=self.recurso_id, fuente_id=fuente_id,
                    precio=precio, unidad=self.inp_unidad.text().strip(),
                    ciudad=self.inp_ciudad.text(), provincia=ambito,
                    fecha_publicacion=self.inp_fecha_pub.text().strip(),
                    fecha_consulta=self.inp_fecha_consulta.text().strip(),
                    vigencia_desde=self.inp_vigencia_desde.text().strip(),
                    vigencia_hasta=self.inp_vigencia_hasta.text().strip(),
                    iva_incluido=self.cmb_iva.currentData(),
                    especificacion=self.inp_especificacion.text(),
                    proveedor=self.inp_proveedor.text(),
                    documento_ref=self.inp_documento.text(),
                    pagina_ref=self.inp_pagina.text(),
                    estado_validacion=self.cmb_estado.currentData(),
                    tipo_precio=self.cmb_tipo.currentData(),
                    notas="Registro manual desde el catálogo de recursos.",
                )
                conn.commit()
            finally:
                conn.close()
        except (ValueError, TypeError) as exc:
            QMessageBox.warning(self, "No se pudo registrar", str(exc))
            return
        self.inp_precio.clear()
        self._cargar_referencias()

    def _aplicar(self):
        fila = self.tabla.currentRow()
        item = self.tabla.item(fila, 0) if fila >= 0 else None
        referencia_id = item.data(Qt.UserRole) if item else None
        if not referencia_id:
            QMessageBox.information(self, "Aplicar referencia",
                                    "Seleccione primero una referencia de la tabla.")
            return
        respuesta = QMessageBox.question(
            self, "Confirmar actualización",
            "Se actualizará el precio activo del catálogo con la referencia seleccionada. "
            "El cambio quedará registrado en el historial de precios. "
            "Los precios ya guardados en presupuestos no se modificarán. ¿Continuar?",
            QMessageBox.Yes | QMessageBox.No,
        )
        if respuesta != QMessageBox.Yes:
            return
        conn = get_db()
        try:
            aplicar_referencia(conn, int(referencia_id))
            conn.commit()
        except ValueError as exc:
            QMessageBox.warning(self, "No se pudo aplicar", str(exc))
            return
        finally:
            conn.close()
        QMessageBox.information(self, "Precio actualizado",
                                "La referencia se aplicó al catálogo y quedó en el historial.")
        self._cargar_recurso()
        self._cargar_referencias()
