# SPDX-License-Identifier: GPL-3.0-or-later
"""Catálogo CPC del SERCOP y asociación opcional con rubros de la biblioteca.

No se precargan códigos inventados ni se fuerza una clasificación CPC a cada
rubro. El catálogo se alimenta desde archivos oficiales o registros del usuario.
"""
from __future__ import annotations

def migrar_catalogo_cpc(conn):
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS catalogo_cpc (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        codigo TEXT NOT NULL UNIQUE,
        descripcion TEXT NOT NULL,
        nivel TEXT DEFAULT '',
        codigo_padre TEXT DEFAULT '',
        version_catalogo TEXT DEFAULT '',
        fuente TEXT DEFAULT '',
        activo INTEGER NOT NULL DEFAULT 1 CHECK (activo IN (0,1)),
        actualizado_en TEXT DEFAULT CURRENT_TIMESTAMP
    );
    CREATE INDEX IF NOT EXISTS idx_cpc_descripcion ON catalogo_cpc(descripcion);
    CREATE TABLE IF NOT EXISTS biblioteca_cu_cpc (
        cu_id INTEGER NOT NULL REFERENCES biblioteca_cu(id) ON DELETE CASCADE,
        cpc_id INTEGER NOT NULL REFERENCES catalogo_cpc(id) ON DELETE RESTRICT,
        observacion TEXT DEFAULT '',
        PRIMARY KEY(cu_id,cpc_id)
    );
    CREATE INDEX IF NOT EXISTS idx_cu_cpc_cpc ON biblioteca_cu_cpc(cpc_id);
    """)

def guardar_codigo_cpc(conn, codigo, descripcion, nivel="", codigo_padre="",
                       version_catalogo="", fuente=""):
    codigo=(codigo or "").strip()
    descripcion=(descripcion or "").strip()
    if not codigo or not descripcion:
        raise ValueError("El código y la descripción CPC son obligatorios.")
    conn.execute("""INSERT INTO catalogo_cpc
        (codigo,descripcion,nivel,codigo_padre,version_catalogo,fuente,activo,actualizado_en)
        VALUES(?,?,?,?,?,?,1,CURRENT_TIMESTAMP)
        ON CONFLICT(codigo) DO UPDATE SET descripcion=excluded.descripcion,
        nivel=excluded.nivel,codigo_padre=excluded.codigo_padre,
        version_catalogo=excluded.version_catalogo,fuente=excluded.fuente,
        activo=1,actualizado_en=CURRENT_TIMESTAMP""",
        (codigo,descripcion,(nivel or "").strip(),(codigo_padre or "").strip(),
         (version_catalogo or "").strip(),(fuente or "").strip()))
    conn.commit()
    return conn.execute("SELECT id FROM catalogo_cpc WHERE codigo=?",(codigo,)).fetchone()[0]

def importar_catalogo_cpc(conn, filas, *, version_catalogo="", fuente=""):
    """Importa filas normalizadas en una transacción atómica.

    No elimina códigos ausentes en el archivo para conservar referencias previas.
    """
    normalizadas=[]
    vistos=set()
    for fila in filas:
        if not isinstance(fila,dict):
            raise ValueError("Cada fila CPC debe ser un diccionario.")
        codigo=(fila.get("codigo") or "").strip()
        descripcion=(fila.get("descripcion") or "").strip()
        if not codigo or not descripcion:
            raise ValueError("Cada fila CPC debe incluir código y descripción.")
        if codigo in vistos:
            raise ValueError(f"El archivo contiene el código CPC duplicado: {codigo}")
        vistos.add(codigo)
        normalizadas.append((codigo,descripcion,(fila.get("nivel") or "").strip(),
            (fila.get("codigo_padre") or "").strip(),
            (fila.get("version_catalogo") or version_catalogo or "").strip(),
            (fila.get("fuente") or fuente or "").strip()))
    if not normalizadas:
        return 0
    conn.execute("SAVEPOINT importar_catalogo_cpc")
    try:
        conn.executemany("""INSERT INTO catalogo_cpc
            (codigo,descripcion,nivel,codigo_padre,version_catalogo,fuente,activo,actualizado_en)
            VALUES(?,?,?,?,?,?,1,CURRENT_TIMESTAMP)
            ON CONFLICT(codigo) DO UPDATE SET descripcion=excluded.descripcion,
            nivel=excluded.nivel,codigo_padre=excluded.codigo_padre,
            version_catalogo=excluded.version_catalogo,fuente=excluded.fuente,
            activo=1,actualizado_en=CURRENT_TIMESTAMP""",normalizadas)
        conn.execute("RELEASE SAVEPOINT importar_catalogo_cpc")
    except Exception:
        conn.execute("ROLLBACK TO SAVEPOINT importar_catalogo_cpc")
        conn.execute("RELEASE SAVEPOINT importar_catalogo_cpc")
        raise
    return len(normalizadas)

def listar_codigos_cpc(conn, buscar="", incluir_inactivos=False):
    sql="SELECT * FROM catalogo_cpc WHERE 1=1"
    args=[]
    if not incluir_inactivos: sql+=" AND activo=1"
    if buscar:
        sql+=" AND (codigo LIKE ? OR descripcion LIKE ?)"
        args.extend([f"%{buscar.strip()}%",f"%{buscar.strip()}%"])
    sql+=" ORDER BY codigo"
    return [dict(r) for r in conn.execute(sql,args)]

def asociar_rubro_cpc(conn, cu_id, cpc_id, observacion=""):
    cu=conn.execute("SELECT 1 FROM biblioteca_cu WHERE id=?",(cu_id,)).fetchone()
    cpc=conn.execute("SELECT activo FROM catalogo_cpc WHERE id=?",(cpc_id,)).fetchone()
    if not cu: raise ValueError("El rubro de la biblioteca no existe.")
    if not cpc or not cpc["activo"]: raise ValueError("El código CPC no existe o está inactivo.")
    conn.execute("""INSERT INTO biblioteca_cu_cpc(cu_id,cpc_id,observacion)
        VALUES(?,?,?) ON CONFLICT(cu_id,cpc_id) DO UPDATE SET observacion=excluded.observacion""",
        (cu_id,cpc_id,(observacion or "").strip()))
    conn.commit()

def quitar_rubro_cpc(conn, cu_id, cpc_id):
    conn.execute("DELETE FROM biblioteca_cu_cpc WHERE cu_id=? AND cpc_id=?",(cu_id,cpc_id))
    conn.commit()

def listar_cpc_de_rubro(conn, cu_id):
    return [dict(r) for r in conn.execute("""SELECT c.*,v.observacion
        FROM biblioteca_cu_cpc v JOIN catalogo_cpc c ON c.id=v.cpc_id
        WHERE v.cu_id=? ORDER BY c.codigo""",(cu_id,))]

def listar_rubros_cpc(conn, cpc_id):
    return [dict(r) for r in conn.execute("""SELECT b.id,b.descripcion,b.unidad,v.observacion
        FROM biblioteca_cu_cpc v JOIN biblioteca_cu b ON b.id=v.cu_id
        WHERE v.cpc_id=? ORDER BY b.descripcion COLLATE NOCASE""",(cpc_id,))]

def leer_archivo_catalogo_cpc(ruta):
    """Lee CSV o Excel y devuelve filas normalizadas sin escribir en SQLite.
    Encabezados aceptados: codigo/cpc/codigo_cpc y descripcion/denominacion.
    """
    from pathlib import Path
    import csv
    import unicodedata
    path=Path(ruta)
    if path.suffix.lower() in (".xlsx",".xlsm"):
        from openpyxl import load_workbook
        wb=load_workbook(path,read_only=True,data_only=True)
        try:
            ws=wb.active
            values=ws.iter_rows(values_only=True)
            headers=next(values,None)
            raw=[dict(zip(headers,row)) for row in values if any(v is not None for v in row)]
        finally:
            wb.close()
    elif path.suffix.lower()==".csv":
        with path.open("r",encoding="utf-8-sig",newline="") as f:
            sample=f.read(4096); f.seek(0)
            try: dialect=csv.Sniffer().sniff(sample,delimiters=";,")
            except csv.Error: dialect=csv.excel
            raw=list(csv.DictReader(f,dialect=dialect))
    else:
        raise ValueError("El catálogo debe estar en formato .csv, .xlsx o .xlsm.")
    def norm(value):
        s=unicodedata.normalize("NFKD",str(value or "").strip().lower())
        return "".join(c for c in s if not unicodedata.combining(c)).replace(" ","_")
    filas=[]
    for n,row in enumerate(raw,start=2):
        d={norm(k):v for k,v in row.items() if k is not None}
        codigo=d.get("codigo") or d.get("cpc") or d.get("codigo_cpc") or d.get("codigo_producto")
        descripcion=d.get("descripcion") or d.get("denominacion") or d.get("nombre")
        if codigo in (None,"") and descripcion in (None,""): continue
        if codigo in (None,"") or descripcion in (None,""):
            raise ValueError(f"Fila {n}: se requiere código y descripción CPC.")
        filas.append({"codigo":str(codigo).strip().removesuffix(".0"),
            "descripcion":str(descripcion).strip(),
            "nivel":str(d.get("nivel") or d.get("nivel_jerarquico") or "").strip(),
            "codigo_padre":str(d.get("codigo_padre") or d.get("padre") or "").strip()})
    if not filas: raise ValueError("No se encontraron filas CPC válidas. Revisa los encabezados del archivo.")
    return filas
