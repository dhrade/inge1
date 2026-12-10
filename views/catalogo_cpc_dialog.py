# SPDX-License-Identifier: GPL-3.0-or-later
"""Gestor de códigos CPC y asignación opcional a rubros de la biblioteca."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QFormLayout,QLabel,
    QLineEdit,QComboBox,QListWidget,QListWidgetItem,QPushButton,QMessageBox,QInputDialog,QFileDialog)

from core.database import get_db
from core.catalogo_cpc import (migrar_catalogo_cpc,listar_codigos_cpc,
    guardar_codigo_cpc,asociar_rubro_cpc,quitar_rubro_cpc,listar_cpc_de_rubro,
    importar_catalogo_cpc,leer_archivo_catalogo_cpc)

class CatalogoCPCDialog(QDialog):
    def __init__(self,parent=None):
        super().__init__(parent)
        self.setWindowTitle("Códigos CPC — SERCOP")
        self.setMinimumSize(820,560)
        root=QVBoxLayout(self)
        root.addWidget(QLabel("La clasificación CPC es opcional por rubro. Un rubro puede no tener código o relacionarse con varios códigos cuando corresponda al objeto y al procedimiento."))
        form=QFormLayout()
        self.cmb_rubro=QComboBox()
        form.addRow("Rubro de la biblioteca:",self.cmb_rubro)
        root.addLayout(form)
        self.cmb_rubro.currentIndexChanged.connect(self._cargar_asignados)
        row=QHBoxLayout()
        self.buscar=QLineEdit()
        self.buscar.setPlaceholderText("Buscar código o descripción CPC…")
        self.buscar.textChanged.connect(self._cargar_catalogo)
        row.addWidget(self.buscar,1)
        btn_nuevo=QPushButton("Agregar código")
        btn_nuevo.clicked.connect(self._nuevo_codigo)
        row.addWidget(btn_nuevo)
        btn_importar=QPushButton("Importar catálogo oficial…")
        btn_importar.setToolTip("Importa un catálogo CPC CSV o Excel; conserva códigos previos no incluidos.")
        btn_importar.clicked.connect(self._importar_catalogo)
        row.addWidget(btn_importar)
        root.addLayout(row)
        lists=QHBoxLayout()
        left=QVBoxLayout(); left.addWidget(QLabel("Catálogo CPC disponible"))
        self.lista_catalogo=QListWidget(); left.addWidget(self.lista_catalogo,1)
        btn_asignar=QPushButton("Asignar al rubro →"); btn_asignar.clicked.connect(self._asignar); left.addWidget(btn_asignar)
        right=QVBoxLayout(); right.addWidget(QLabel("Códigos asociados al rubro"))
        self.lista_asignados=QListWidget(); right.addWidget(self.lista_asignados,1)
        btn_quitar=QPushButton("Quitar asociación"); btn_quitar.clicked.connect(self._quitar); right.addWidget(btn_quitar)
        lists.addLayout(left,1); lists.addLayout(right,1); root.addLayout(lists,1)
        cerrar=QPushButton("Cerrar"); cerrar.clicked.connect(self.accept); root.addWidget(cerrar)
        self._cargar_rubros(); self._cargar_catalogo()

    def _cargar_rubros(self):
        c=get_db()
        try:
            migrar_catalogo_cpc(c)
            rows=c.execute("SELECT id,descripcion,unidad FROM biblioteca_cu ORDER BY descripcion COLLATE NOCASE").fetchall()
        finally: c.close()
        self.cmb_rubro.clear()
        for r in rows: self.cmb_rubro.addItem(f'{r["descripcion"]} ({r["unidad"] or "s/u"}) · #{r["id"]}',r["id"])
        self._cargar_asignados()

    def _rubro_id(self): return self.cmb_rubro.currentData()

    def _cargar_catalogo(self,*_):
        c=get_db()
        try: rows=listar_codigos_cpc(c,self.buscar.text())
        finally: c.close()
        self.lista_catalogo.clear()
        for r in rows:
            it=QListWidgetItem(f'{r["codigo"]} · {r["descripcion"]}')
            it.setData(Qt.UserRole,r["id"]); self.lista_catalogo.addItem(it)

    def _cargar_asignados(self,*_):
        rid=self._rubro_id(); self.lista_asignados.clear()
        if not rid: return
        c=get_db()
        try: rows=listar_cpc_de_rubro(c,rid)
        finally: c.close()
        for r in rows:
            it=QListWidgetItem(f'{r["codigo"]} · {r["descripcion"]}')
            it.setData(Qt.UserRole,r["id"]); self.lista_asignados.addItem(it)

    def _importar_catalogo(self):
        ruta,_=QFileDialog.getOpenFileName(self,"Importar catálogo CPC","","Catálogo CPC (*.csv *.xlsx *.xlsm)")
        if not ruta: return
        version,ok=QInputDialog.getText(self,"Versión del catálogo","Versión o fecha de publicación (opcional):")
        if not ok: return
        try:
            filas=leer_archivo_catalogo_cpc(ruta)
            c=get_db()
            try: total=importar_catalogo_cpc(c,filas,version_catalogo=version,fuente=ruta.split("/")[-1])
            finally: c.close()
            QMessageBox.information(self,"Catálogo importado",f"Se procesaron {total} códigos CPC. Los códigos anteriores no incluidos en el archivo se conservaron.")
            self._cargar_catalogo()
        except Exception as exc:
            QMessageBox.warning(self,"No se pudo importar",str(exc))

    def _nuevo_codigo(self):
        codigo,ok=QInputDialog.getText(self,"Nuevo código CPC","Código CPC:")
        if not ok: return
        descripcion,ok=QInputDialog.getText(self,"Nuevo código CPC","Descripción oficial:")
        if not ok: return
        try:
            c=get_db()
            try: guardar_codigo_cpc(c,codigo,descripcion,fuente="Registro manual; verificar contra catálogo oficial SERCOP")
            finally: c.close()
            self._cargar_catalogo()
        except Exception as exc: QMessageBox.warning(self,"No se pudo guardar",str(exc))

    def _asignar(self):
        rid=self._rubro_id(); it=self.lista_catalogo.currentItem()
        if not rid or not it:
            QMessageBox.information(self,"Selecciona datos","Selecciona un rubro y un código CPC.")
            return
        c=get_db()
        try: asociar_rubro_cpc(c,rid,it.data(Qt.UserRole))
        except Exception as exc: QMessageBox.warning(self,"No se pudo asignar",str(exc))
        finally: c.close()
        self._cargar_asignados()

    def _quitar(self):
        rid=self._rubro_id(); it=self.lista_asignados.currentItem()
        if not rid or not it: return
        c=get_db()
        try: quitar_rubro_cpc(c,rid,it.data(Qt.UserRole))
        finally: c.close()
        self._cargar_asignados()
