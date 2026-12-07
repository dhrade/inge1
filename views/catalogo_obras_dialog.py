# SPDX-License-Identifier: GPL-3.0-or-later
"""Gestor de tipos de obra y especialidades configurables."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QLabel, QLineEdit,
    QTextEdit, QListWidget, QListWidgetItem, QPushButton, QMessageBox,
    QComboBox, QSplitter, QWidget,
)

from core.database import get_db
from core.catalogo_obras import (
    migrar_catalogo_obras, listar_tipos_obra, listar_especialidades,
    crear_tipo_obra, crear_especialidad, cambiar_estado_tipo_obra,
    cambiar_estado_especialidad,
)


class CatalogoObrasDialog(QDialog):
    """Permite ampliar y desactivar tipos de obra y sus especialidades."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Tipos de obra y especialidades")
        self.setMinimumSize(760, 480)
        self._build()
        self._cargar_tipos()

    def _build(self):
        root = QVBoxLayout(self)
        root.addWidget(QLabel(
            "Biblioteca de construcción configurable. Puedes agregar nuevas "
            "familias de obra y especialidades sin modificar el programa."
        ))
        split = QSplitter(Qt.Horizontal)
        left, right = QWidget(), QWidget()
        lv, rv = QVBoxLayout(left), QVBoxLayout(right)
        lv.addWidget(QLabel("Tipos de obra"))
        self.lista_tipos = QListWidget()
        self.lista_tipos.currentItemChanged.connect(self._cargar_especialidades)
        lv.addWidget(self.lista_tipos, 1)
        self.btn_estado_tipo = QPushButton("Activar / desactivar tipo")
        self.btn_estado_tipo.clicked.connect(self._alternar_tipo)
        lv.addWidget(self.btn_estado_tipo)

        rv.addWidget(QLabel("Especialidades del tipo seleccionado"))
        self.lista_especialidades = QListWidget()
        rv.addWidget(self.lista_especialidades, 1)
        self.btn_estado_esp = QPushButton("Activar / desactivar especialidad")
        self.btn_estado_esp.clicked.connect(self._alternar_especialidad)
        rv.addWidget(self.btn_estado_esp)
        split.addWidget(left)
        split.addWidget(right)
        root.addWidget(split, 1)

        form_tipo = QFormLayout()
        self.in_codigo = QLineEdit()
        self.in_codigo.setPlaceholderText("Ej. FERRO")
        self.in_nombre = QLineEdit()
        self.in_descripcion = QLineEdit()
        form_tipo.addRow("Código:", self.in_codigo)
        form_tipo.addRow("Nuevo tipo de obra:", self.in_nombre)
        form_tipo.addRow("Descripción:", self.in_descripcion)
        btn_tipo = QPushButton("Agregar tipo")
        btn_tipo.clicked.connect(self._crear_tipo)
        form_tipo.addRow(btn_tipo)
        root.addLayout(form_tipo)

        form_esp = QHBoxLayout()
        self.in_especialidad = QLineEdit()
        self.in_especialidad.setPlaceholderText("Nueva especialidad")
        btn_esp = QPushButton("Agregar especialidad al tipo seleccionado")
        btn_esp.clicked.connect(self._crear_especialidad)
        form_esp.addWidget(self.in_especialidad, 1)
        form_esp.addWidget(btn_esp)
        root.addLayout(form_esp)

        cerrar = QPushButton("Cerrar")
        cerrar.clicked.connect(self.accept)
        root.addWidget(cerrar)

    def _cargar_tipos(self):
        conn = get_db()
        try:
            migrar_catalogo_obras(conn)
            rows = listar_tipos_obra(conn, incluir_inactivos=True)
        finally:
            conn.close()
        actual = self.lista_tipos.currentItem()
        actual_id = actual.data(Qt.UserRole) if actual else None
        self.lista_tipos.clear()
        for row in rows:
            estado = "" if row["activo"] else " [INACTIVO]"
            item = QListWidgetItem(f'{row["nombre"]}{estado} · {row["codigo"]}')
            item.setData(Qt.UserRole, row["id"])
            item.setData(Qt.UserRole + 1, row["activo"])
            self.lista_tipos.addItem(item)
            if row["id"] == actual_id:
                self.lista_tipos.setCurrentItem(item)
        if self.lista_tipos.count() and self.lista_tipos.currentRow() < 0:
            self.lista_tipos.setCurrentRow(0)
        self._cargar_especialidades()

    def _tipo_actual(self):
        item = self.lista_tipos.currentItem()
        return item.data(Qt.UserRole) if item else None

    def _cargar_especialidades(self, *_):
        tipo_id = self._tipo_actual()
        self.lista_especialidades.clear()
        if not tipo_id:
            return
        conn = get_db()
        try:
            rows = listar_especialidades(conn, tipo_id, incluir_inactivos=True)
        finally:
            conn.close()
        for row in rows:
            estado = "" if row["activo"] else " [INACTIVA]"
            item = QListWidgetItem(row["nombre"] + estado)
            item.setData(Qt.UserRole, row["id"])
            item.setData(Qt.UserRole + 1, row["activo"])
            self.lista_especialidades.addItem(item)

    def _crear_tipo(self):
        try:
            conn = get_db()
            try:
                crear_tipo_obra(conn, self.in_codigo.text(), self.in_nombre.text(),
                                self.in_descripcion.text())
            finally:
                conn.close()
            self.in_codigo.clear()
            self.in_nombre.clear()
            self.in_descripcion.clear()
            self._cargar_tipos()
        except (ValueError, Exception) as exc:
            QMessageBox.warning(self, "No se pudo agregar", str(exc))

    def _crear_especialidad(self):
        tipo_id = self._tipo_actual()
        if not tipo_id:
            QMessageBox.information(self, "Selecciona un tipo", "Primero selecciona un tipo de obra.")
            return
        try:
            conn = get_db()
            try:
                crear_especialidad(conn, tipo_id, self.in_especialidad.text())
            finally:
                conn.close()
            self.in_especialidad.clear()
            self._cargar_especialidades()
        except Exception as exc:
            QMessageBox.warning(self, "No se pudo agregar", str(exc))

    def _alternar_tipo(self):
        item = self.lista_tipos.currentItem()
        if not item:
            return
        conn = get_db()
        try:
            cambiar_estado_tipo_obra(conn, item.data(Qt.UserRole), not bool(item.data(Qt.UserRole + 1)))
        finally:
            conn.close()
        self._cargar_tipos()

    def _alternar_especialidad(self):
        item = self.lista_especialidades.currentItem()
        if not item:
            return
        conn = get_db()
        try:
            cambiar_estado_especialidad(conn, item.data(Qt.UserRole), not bool(item.data(Qt.UserRole + 1)))
        finally:
            conn.close()
        self._cargar_especialidades()
