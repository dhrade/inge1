# SPDX-License-Identifier: GPL-3.0-or-later
"""Gestor básico de expediente de contratación por proyecto."""
import os
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QFormLayout,QLabel,
    QComboBox,QLineEdit,QPlainTextEdit,QPushButton,QTableWidget,QTableWidgetItem,
    QHeaderView,QMessageBox,QInputDialog,QFileDialog,QTabWidget,QWidget)
from PySide6.QtCore import Qt,QUrl
from PySide6.QtGui import QDesktopServices
from core.expedientes_contratacion import (
    crear_expediente,listar_expedientes,guardar_expediente,
    agregar_requisito,listar_requisitos,actualizar_requisito,eliminar_requisito,
    importar_requisitos_csv,exportar_requisitos_csv,crear_plantilla_requisitos_csv,
    crear_documento,listar_documentos,listar_versiones_documento,
    registrar_version_documento,actualizar_documento,almacenar_archivo_documento,
    actualizar_ruta_version_documento,resolver_ruta_archivo_documento,eliminar_documento)


class ContratacionDialog(QDialog):
    def __init__(self, proyecto_id, nombre_proyecto="", parent=None):
        super().__init__(parent)
        self.proyecto_id=int(proyecto_id)
        self.setWindowTitle("Expediente de contratación · Ecuador")
        self.resize(1050,690)
        root=QVBoxLayout(self)
        root.addWidget(QLabel(f"<b>Proyecto:</b> {nombre_proyecto or self.proyecto_id}"))
        top=QHBoxLayout()
        self.cmb_exp=QComboBox()
        self.cmb_exp.currentIndexChanged.connect(self._cambiar_expediente)
        top.addWidget(QLabel("Expediente:"))
        top.addWidget(self.cmb_exp,1)
        self.btn_nuevo=QPushButton("Nuevo expediente")
        self.btn_nuevo.clicked.connect(self._nuevo)
        top.addWidget(self.btn_nuevo)
        root.addLayout(top)
        form=QFormLayout()
        self.naturaleza=QComboBox(); self.naturaleza.addItem("Obra privada","privada"); self.naturaleza.addItem("Obra pública","publica")
        self.procedimiento=QLineEdit(); self.objeto=QLineEdit(); self.cpc=QLineEdit()
        self.presupuesto=QLineEdit(); self.plazo=QLineEdit(); self.fase=QLineEdit()
        self.pliego=QLineEdit(); self.norma=QLineEdit(); self.fuente=QLineEdit()
        self.vae=QComboBox(); self.vae.addItem("Por verificar","por_verificar"); self.vae.addItem("Sí","si"); self.vae.addItem("No","no")
        self.vae_pct=QLineEdit()
        self.desag=QComboBox(); self.desag.addItem("Por verificar","por_verificar"); self.desag.addItem("Sí","si"); self.desag.addItem("No","no")
        self.part_ec=QLineEdit()
        self.obs=QPlainTextEdit(); self.obs.setMaximumHeight(58)
        form.addRow("Naturaleza",self.naturaleza); form.addRow("Procedimiento",self.procedimiento)
        form.addRow("Objeto de contratación",self.objeto); form.addRow("CPC del objeto (opcional)",self.cpc)
        form.addRow("Presupuesto referencial",self.presupuesto); form.addRow("Plazo (días)",self.plazo)
        form.addRow("Fase",self.fase); form.addRow("Versión del pliego",self.pliego)
        form.addRow("Versión normativa consultada",self.norma); form.addRow("Fuente / URL del pliego",self.fuente)
        form.addRow("VAE aplicable",self.vae); form.addRow("VAE (%) — si corresponde",self.vae_pct)
        form.addRow("Desagregación tecnológica",self.desag); form.addRow("Participación ecuatoriana (%)",self.part_ec)
        form.addRow("Observaciones",self.obs)
        root.addLayout(form)
        save=QPushButton("Guardar datos del expediente"); save.clicked.connect(self._guardar)
        root.addWidget(save)
        tabs=QTabWidget()
        tab_req=QWidget()
        req_layout=QVBoxLayout(tab_req)
        req_layout.addWidget(QLabel("<b>Checklist</b> — lista editable; verifica cada punto contra el pliego vigente. No se cargan requisitos como obligatorios automáticamente."))
        actions=QHBoxLayout()
        add=QPushButton("Agregar requisito"); add.clicked.connect(self._agregar)
        edit=QPushButton("Editar requisito"); edit.clicked.connect(self._editar)
        status=QPushButton("Cambiar estado"); status.clicked.connect(self._estado)
        delete=QPushButton("Eliminar requisito"); delete.clicked.connect(self._eliminar)
        importar=QPushButton("Importar checklist CSV"); importar.clicked.connect(self._importar_csv)
        exportar=QPushButton("Exportar checklist CSV"); exportar.clicked.connect(self._exportar_csv)
        plantilla=QPushButton("Crear plantilla CSV"); plantilla.clicked.connect(self._plantilla_csv)
        actions.addWidget(add); actions.addWidget(edit); actions.addWidget(status); actions.addWidget(delete)
        actions.addWidget(importar); actions.addWidget(exportar); actions.addWidget(plantilla); actions.addStretch(1)
        req_layout.addLayout(actions)
        self.tabla=QTableWidget(0,7)
        self.tabla.setHorizontalHeaderLabels(["Fase","Requisito / documento","Estado","Exigido en pliego","Fuente","Archivo / referencia","Observaciones"])
        self.tabla.horizontalHeader().setSectionResizeMode(1,QHeaderView.Stretch)
        self.tabla.horizontalHeader().setSectionResizeMode(6,QHeaderView.Stretch)
        self.tabla.setSelectionBehavior(QTableWidget.SelectRows)
        self.tabla.setEditTriggers(QTableWidget.NoEditTriggers)
        req_layout.addWidget(self.tabla,1)
        tabs.addTab(tab_req,"Checklist")

        tab_docs=QWidget()
        docs_layout=QVBoxLayout(tab_docs)
        docs_layout.addWidget(QLabel("Registro documental por fase. Se conserva el historial de versiones y se referencia el archivo en su ubicación original; no se copia ni se elimina del disco."))
        docs_actions=QHBoxLayout()
        btn_doc=QPushButton("Registrar documento"); btn_doc.clicked.connect(self._agregar_documento)
        btn_version=QPushButton("Añadir versión"); btn_version.clicked.connect(self._nueva_version)
        btn_hist=QPushButton("Ver historial"); btn_hist.clicked.connect(self._ver_historial)
        btn_open=QPushButton("Abrir archivo"); btn_open.clicked.connect(self._abrir_documento)
        btn_estado=QPushButton("Cambiar estado"); btn_estado.clicked.connect(self._estado_documento)
        docs_actions.addWidget(btn_doc); docs_actions.addWidget(btn_version)
        docs_actions.addWidget(btn_hist); docs_actions.addWidget(btn_open)
        docs_actions.addWidget(btn_estado); docs_actions.addStretch(1)
        docs_layout.addLayout(docs_actions)
        self.tabla_docs=QTableWidget(0,8)
        self.tabla_docs.setHorizontalHeaderLabels(["Fase","Tipo","Documento","Requisito vinculado","Versión","Estado","Fecha","Archivo"])
        self.tabla_docs.horizontalHeader().setSectionResizeMode(2,QHeaderView.Stretch)
        self.tabla_docs.horizontalHeader().setSectionResizeMode(7,QHeaderView.Stretch)
        self.tabla_docs.setSelectionBehavior(QTableWidget.SelectRows)
        self.tabla_docs.setEditTriggers(QTableWidget.NoEditTriggers)
        docs_layout.addWidget(self.tabla_docs,1)
        tabs.addTab(tab_docs,"Documentos")
        root.addWidget(tabs,1)
        self._documentos=[]
        close=QPushButton("Cerrar"); close.clicked.connect(self.accept)
        root.addWidget(close)
        self._expedientes=[]
        self._requisitos=[]
        self._refrescar_expedientes()

    def _conn(self):
        from core.database import get_db
        return get_db()

    def _refrescar_expedientes(self, seleccionar=None):
        with self._conn() as c:
            self._expedientes=listar_expedientes(c,self.proyecto_id)
        self.cmb_exp.blockSignals(True); self.cmb_exp.clear()
        for e in self._expedientes:
            self.cmb_exp.addItem(f"#{e['id']} · {e['naturaleza']} · {e['objeto'] or 'Sin objeto'}",e['id'])
        idx=next((i for i,e in enumerate(self._expedientes) if e['id']==seleccionar),0)
        if self._expedientes: self.cmb_exp.setCurrentIndex(idx)
        self.cmb_exp.blockSignals(False)
        self._cargar()
        self._refrescar_documentos()

    def _cambiar_expediente(self):
        self._cargar()
        self._refrescar_documentos()

    def _nuevo(self):
        naturaleza=self.naturaleza.currentData() or "privada"
        with self._conn() as c: eid=crear_expediente(c,self.proyecto_id,naturaleza)
        self._refrescar_expedientes(eid)

    def _cargar(self):
        eid=self.cmb_exp.currentData()
        if not eid:
            self.tabla.setRowCount(0)
            if hasattr(self, "tabla_docs"): self.tabla_docs.setRowCount(0)
            return
        e=next((x for x in self._expedientes if x['id']==eid),None)
        if not e: return
        def setc(w,v):
            i=w.findData(v); w.setCurrentIndex(max(0,i))
        setc(self.naturaleza,e['naturaleza'])
        self.procedimiento.setText(e['procedimiento'] or '')
        self.objeto.setText(e['objeto'] or ''); self.cpc.setText(e['cpc_objeto'] or '')
        self.presupuesto.setText('' if e['presupuesto_referencial'] is None else str(e['presupuesto_referencial']))
        self.plazo.setText('' if e['plazo_dias'] is None else str(e['plazo_dias']))
        self.fase.setText(e['fase'] or ''); self.pliego.setText(e['version_pliego'] or '')
        self.norma.setText(e['version_normativa'] or ''); self.fuente.setText(e['fuente_pliego'] or '')
        setc(self.vae,e['vae_aplica']); self.vae_pct.setText('' if e['vae_porcentaje'] is None else str(e['vae_porcentaje']))
        setc(self.desag,e['desagregacion_aplica']); self.part_ec.setText('' if e['participacion_ecuatoriana'] is None else str(e['participacion_ecuatoriana']))
        self.obs.setPlainText(e['observaciones'] or '')
        with self._conn() as c: self._requisitos=listar_requisitos(c,eid)
        self.tabla.setRowCount(len(self._requisitos))
        for row,r in enumerate(self._requisitos):
            vals=[r['fase'],r['requisito'],r['estado'],"Sí" if r['exigido_en_pliego'] else "No",r['fuente'],r['archivo_referencia'],r['observaciones']]
            for col,val in enumerate(vals):
                item=QTableWidgetItem(str(val or '')); item.setData(Qt.UserRole,r['id'])
                self.tabla.setItem(row,col,item)

    def _guardar(self):
        eid=self.cmb_exp.currentData()
        if not eid: return
        def num(txt,cast):
            t=txt.strip()
            return cast(t) if t else None
        try:
            data={"naturaleza":self.naturaleza.currentData(),"procedimiento":self.procedimiento.text().strip(),
              "objeto":self.objeto.text().strip(),"cpc_objeto":self.cpc.text().strip(),
              "presupuesto_referencial":num(self.presupuesto.text(),float),"plazo_dias":num(self.plazo.text(),int),
              "fase":self.fase.text().strip(),"version_pliego":self.pliego.text().strip(),
              "version_normativa":self.norma.text().strip(),"fuente_pliego":self.fuente.text().strip(),
              "vae_aplica":self.vae.currentData(),"vae_porcentaje":num(self.vae_pct.text(),float),
              "desagregacion_aplica":self.desag.currentData(),"participacion_ecuatoriana":num(self.part_ec.text(),float),
              "observaciones":self.obs.toPlainText()}
            with self._conn() as c: guardar_expediente(c,eid,data)
            self._refrescar_expedientes(eid)
            QMessageBox.information(self,"Contratación","Expediente guardado.")
        except (ValueError,TypeError) as ex: QMessageBox.warning(self,"Dato inválido",str(ex))

    def _importar_csv(self):
        eid=self.cmb_exp.currentData()
        if not eid: return
        ruta,_=QFileDialog.getOpenFileName(self,"Importar checklist","",
            "Archivos CSV (*.csv);;Todos los archivos (*)")
        if not ruta: return
        try:
            with self._conn() as c: total=importar_requisitos_csv(c,eid,ruta)
            self._cargar()
            QMessageBox.information(self,"Importación",f"Se importaron {total} requisitos. Los existentes se conservaron.")
        except Exception as exc:
            QMessageBox.warning(self,"No se pudo importar",str(exc))

    def _exportar_csv(self):
        eid=self.cmb_exp.currentData()
        if not eid: return
        ruta,_=QFileDialog.getSaveFileName(self,"Exportar checklist","checklist_contratacion.csv",
            "Archivos CSV (*.csv)")
        if not ruta: return
        try:
            with self._conn() as c: total=exportar_requisitos_csv(c,eid,ruta)
            QMessageBox.information(self,"Exportación",f"Se exportaron {total} requisitos.")
        except Exception as exc:
            QMessageBox.warning(self,"No se pudo exportar",str(exc))

    def _plantilla_csv(self):
        ruta,_=QFileDialog.getSaveFileName(self,"Crear plantilla editable",
            "plantilla_requisitos_contratacion.csv","Archivos CSV (*.csv)")
        if not ruta: return
        try:
            crear_plantilla_requisitos_csv(ruta)
            QMessageBox.information(self,"Plantilla","Plantilla CSV creada. Complétala con los requisitos del pliego aplicable.")
        except Exception as exc:
            QMessageBox.warning(self,"No se pudo crear la plantilla",str(exc))

    def _agregar(self):
        eid=self.cmb_exp.currentData()
        if not eid: return
        nombre,ok=QInputDialog.getText(self,"Nuevo requisito","Nombre del requisito o documento:")
        if not ok or not nombre.strip(): return
        fase,ok=QInputDialog.getText(self,"Fase","Fase (preparatoria, oferta, ejecución, cierre…):")
        if not ok: return
        with self._conn() as c: agregar_requisito(c,eid,nombre,fase=fase)
        self._cargar()

    def _editar(self):
        row=self.tabla.currentRow()
        if row<0 or row>=len(self._requisitos): return
        r=self._requisitos[row]
        nombre,ok=QInputDialog.getText(self,"Editar requisito","Requisito:",text=r["requisito"])
        if not ok or not nombre.strip(): return
        fase,ok=QInputDialog.getText(self,"Editar requisito","Fase:",text=r["fase"] or "")
        if not ok: return
        fuente,ok=QInputDialog.getText(self,"Editar requisito","Fuente / cláusula del pliego:",text=r["fuente"] or "")
        if not ok: return
        archivo,ok=QInputDialog.getText(self,"Editar requisito","Archivo / referencia:",text=r["archivo_referencia"] or "")
        if not ok: return
        obs,ok=QInputDialog.getText(self,"Editar requisito","Observaciones:",text=r["observaciones"] or "")
        if not ok: return
        with self._conn() as c:
            actualizar_requisito(c,r["id"],requisito=nombre.strip(),fase=fase,
                fuente=fuente,archivo_referencia=archivo,observaciones=obs)
        self._cargar()

    def _estado(self):
        row=self.tabla.currentRow()
        if row<0 or row>=len(self._requisitos): return
        opciones=["pendiente","en_proceso","cumplido","no_aplica"]
        estado,ok=QInputDialog.getItem(self,"Estado","Selecciona:",opciones,opciones.index(self._requisitos[row]['estado']),False)
        if not ok: return
        with self._conn() as c: actualizar_requisito(c,self._requisitos[row]['id'],estado=estado)
        self._cargar()

    def _eliminar(self):
        row=self.tabla.currentRow()
        if row<0 or row>=len(self._requisitos): return
        r=self._requisitos[row]
        if QMessageBox.question(self,"Eliminar",f"¿Eliminar «{r['requisito']}»?")!=QMessageBox.Yes: return
        with self._conn() as c: eliminar_requisito(c,r['id'])
        self._cargar()


    def _refrescar_documentos(self):
        eid=self.cmb_exp.currentData()
        if not eid:
            self._documentos=[]; self.tabla_docs.setRowCount(0); return
        with self._conn() as c:
            self._documentos=listar_documentos(c,eid)
        self.tabla_docs.setRowCount(len(self._documentos))
        for row,d in enumerate(self._documentos):
            vinculo=f'Req. #{d["requisito_id"]}' if d.get("requisito_id") else "—"
            vals=[d["fase"],d["tipo"],d["nombre"],vinculo,
                  f'v{d["numero_version"] or 0}',d["estado"],
                  d["fecha_documento"],os.path.basename(d["archivo_ruta"] or "")]
            for col,val in enumerate(vals):
                item=QTableWidgetItem(str(val or ""))
                item.setData(Qt.UserRole,d["id"])
                self.tabla_docs.setItem(row,col,item)

    def _documento_actual(self):
        row=self.tabla_docs.currentRow()
        if row<0 or row>=len(self._documentos):
            QMessageBox.information(self,"Documentos","Selecciona primero un documento.")
            return None
        return self._documentos[row]

    def _agregar_documento(self):
        eid=self.cmb_exp.currentData()
        if not eid: return
        nombre,ok=QInputDialog.getText(self,"Registrar documento","Nombre del documento:")
        if not ok or not nombre.strip(): return
        fase,ok=QInputDialog.getText(self,"Fase documental","Fase (preparatoria, precontractual, suscripción, ejecución, cierre…):")
        if not ok: return
        tipo,ok=QInputDialog.getText(self,"Tipo de documento","Tipo / categoría:")
        if not ok: return
        opciones=["— Sin vincular —"] + [
            f'#{r["id"]} · {r["fase"] or "Sin fase"} · {r["requisito"]}'
            for r in self._requisitos]
        elegido,ok=QInputDialog.getItem(self,"Vincular al checklist",
            "Requisito relacionado (opcional):",opciones,0,False)
        if not ok: return
        requisito_id=(self._requisitos[opciones.index(elegido)-1]["id"]
                      if opciones.index(elegido)>0 else None)
        ruta,_=QFileDialog.getOpenFileName(self,"Seleccionar archivo del documento","",
            "Documentos (*.pdf *.doc *.docx *.xls *.xlsx *.odt *.ods *.jpg *.jpeg *.png);;Todos los archivos (*)")
        if not ruta: return
        fecha,ok=QInputDialog.getText(self,"Fecha del documento","Fecha (AAAA-MM-DD), si se conoce:")
        if not ok: return
        fuente,ok=QInputDialog.getText(self,"Fuente","Fuente, URL o referencia:")
        if not ok: return
        did=None
        archivo_guardado=None
        try:
            with self._conn() as c:
                did=crear_documento(c,eid,nombre,"",fase,tipo,fecha,fuente,
                                    requisito_id=requisito_id)
                archivo_guardado=almacenar_archivo_documento(eid,did,1,ruta)
                actualizar_ruta_version_documento(c,did,1,archivo_guardado)
            self._refrescar_documentos()
        except Exception as exc:
            if did is not None:
                try:
                    with self._conn() as c: eliminar_documento(c,did)
                except Exception: pass
            if archivo_guardado:
                try: os.remove(str(resolver_ruta_archivo_documento(archivo_guardado)))
                except OSError: pass
            QMessageBox.warning(self,"No se pudo registrar",str(exc))

    def _nueva_version(self):
        d=self._documento_actual()
        if not d: return
        ruta,_=QFileDialog.getOpenFileName(self,"Seleccionar nueva versión","",
            "Documentos (*);;Todos los archivos (*)")
        if not ruta: return
        fecha,ok=QInputDialog.getText(self,"Fecha de la versión","Fecha (AAAA-MM-DD), si se conoce:")
        if not ok: return
        fuente,ok=QInputDialog.getText(self,"Fuente","Fuente, URL o referencia:")
        if not ok: return
        nota,ok=QInputDialog.getText(self,"Observación","Nota de esta versión:")
        if not ok: return
        numero=int(d["numero_version"] or 0)+1
        archivo_guardado=None
        try:
            archivo_guardado=almacenar_archivo_documento(
                d["expediente_id"],d["id"],numero,ruta)
            with self._conn() as c:
                registrado=registrar_version_documento(
                    c,d["id"],archivo_guardado,fecha,fuente,nota)
            self._refrescar_documentos()
            QMessageBox.information(self,"Versión registrada",
                f"Se guardó la versión {registrado} dentro de los datos de la aplicación. La anterior se conservó.")
        except Exception as exc:
            if archivo_guardado:
                try: os.remove(str(resolver_ruta_archivo_documento(archivo_guardado)))
                except OSError: pass
            QMessageBox.warning(self,"No se pudo registrar la versión",str(exc))

    def _ver_historial(self):
        d=self._documento_actual()
        if not d: return
        with self._conn() as c:
            versiones=listar_versiones_documento(c,d["id"])
        lineas=[]
        for v in versiones:
            lineas.append(f'Versión {v["numero_version"]} | {v["fecha_documento"] or "sin fecha"}\\n'
                          f'Archivo: {v["archivo_ruta"]}\\nFuente: {v["fuente"]}\\nNota: {v["observaciones"]}')
        QMessageBox.information(self,"Historial de versiones","\\n\\n".join(lineas) or "Sin versiones.")

    def _abrir_documento(self):
        d=self._documento_actual()
        if not d: return
        ruta=str(resolver_ruta_archivo_documento(d["archivo_ruta"] or ""))
        if not d["archivo_ruta"] or not os.path.isfile(ruta):
            QMessageBox.warning(self,"Archivo no disponible",
                "La ruta registrada no existe o el archivo fue movido. Registra una nueva versión con su ubicación actual.")
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(ruta))


    def _estado_documento(self):
        d=self._documento_actual()
        if not d: return
        opciones=["borrador","en_revision","vigente","reemplazado","anulado"]
        actual=d["estado"] if d["estado"] in opciones else "vigente"
        estado,ok=QInputDialog.getItem(self,"Estado documental","Selecciona:",opciones,opciones.index(actual),False)
        if not ok: return
        try:
            with self._conn() as c:
                actualizar_documento(c,d["id"],estado=estado)
            self._refrescar_documentos()
        except Exception as exc:
            QMessageBox.warning(self,"No se pudo actualizar",str(exc))
