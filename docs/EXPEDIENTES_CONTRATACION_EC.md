# Expedientes de contratación — Presupuesto Ec

## Alcance

Cada proyecto puede tener uno o varios expedientes, clasificados como obra pública o privada. El expediente registra el procedimiento, objeto, CPC del objeto (opcional), presupuesto referencial, plazo, fase, versión del pliego, versión normativa consultada y fuente documental.

La lista de requisitos es editable por expediente. Cada elemento admite fase, detalle, estado, marca de si está expresamente exigido en el pliego, fuente, referencia de archivo, fecha límite y observaciones.

## VAE y desagregación tecnológica

Se almacenan por separado. La aplicabilidad puede quedar en **por verificar**, sí o no. Los porcentajes son opcionales y no se calculan ni precargan automáticamente. La herramienta no presume que VAE y desagregación tecnológica sean equivalentes.

## Criterio de uso

- El CPC del objeto de contratación es opcional hasta que se verifique el objeto y el catálogo vigente.
- Los CPC asociados a rubros se administran aparte en el catálogo CPC; no se exige que todos los rubros tengan CPC.
- No se precargan porcentajes, umbrales, garantías ni documentos como obligaciones universales.
- La lista debe contrastarse con el pliego, procedimiento, normativa y modelos vigentes de SERCOP aplicables a cada contratación.
- La información de este expediente no modifica partidas, APU, precios, cronogramas ni presupuestos existentes.

## Registro documental y versiones

La pestaña **Documentos** permite registrar archivos por fase (preparatoria, precontractual, suscripción, ejecución, cierre u otra definida por el usuario), tipo, nombre, estado, fecha y fuente. Se puede abrir el archivo, cambiar su estado y añadir nuevas versiones.

Cada documento puede vincularse opcionalmente a un requisito del checklist del mismo expediente. La tabla documental muestra esa relación para facilitar la trazabilidad requisito-documento.

Cada documento conserva una secuencia de versiones numeradas. Al añadir una versión, el archivo se copia a la carpeta de datos de la aplicación: `uploads/expedientes/<expediente>/<documento>/vN/`. La base registra rutas relativas a la carpeta de datos del usuario, lo que facilita restaurar respaldos o trasladar los datos a otro equipo. La versión anterior no se sobrescribe. Los archivos originales seleccionados por el usuario no se modifican ni eliminan. El respaldo automático y manual genera, junto al archivo SQLite, un ZIP compañero `<nombre-del-backup>.uploads.zip` con los documentos de expedientes. Al restaurar o trasladar un respaldo, se deben conservar ambos archivos y extraer el ZIP dentro de la carpeta `uploads` de los datos de usuario para reconstruir la misma estructura.

Estados documentales disponibles: borrador, en revisión, vigente, reemplazado y anulado. Estos estados son de control interno y no sustituyen la validación formal que corresponda a cada procedimiento.

## Migración

La migración crea `expedientes_contratacion`, `requisitos_contratacion`, `documentos_expediente` y `versiones_documento`, con borrado en cascada al eliminar el proyecto o expediente. Las versiones se conservan como historial mientras exista el expediente. No modifica tablas ni datos de presupuestos existentes.

## Intercambio de checklist

La ventana permite importar y exportar requisitos mediante CSV compatible con Excel, con codificación UTF-8 con BOM. También genera una plantilla vacía. Columnas: fase, requisito, detalle, exigido_en_pliego, fuente, archivo_referencia, fecha_limite, observaciones y orden.

La importación agrega filas sin borrar las existentes y valida el archivo antes de guardar. Si una fila falla, la operación completa se revierte. La plantilla se entrega vacía deliberadamente: los requisitos deben copiarse del pliego y documentos aplicables, no se asumen como formularios oficiales de SERCOP.

## Referencias normativas verificadas (consulta: 2026-12-09)

- Reglamento General a la LOSNCP, Decreto Ejecutivo 193, publicado el 28-10-2025 y reformado por última vez el 30-07-2026: https://portal.compraspublicas.gob.ec/sercop/wp-content/uploads/2026/08/REGLAMENTO-DE-LA-LEY-ORGANICA-SISTEMA-NACIONAL-CONTRATACION-PUBLICA.pdf
- Art. 22: información relevante que puede incluir, entre otros, estudios de desagregación tecnológica cuando sean requeridos, estudios/diseños, especificaciones, certificaciones, pliegos, cronograma, actas e informes.
- Art. 71 del texto reformado: para licitación de obras con presupuesto referencial igual o superior a USD 1.000.000, la entidad aprueba el estudio de desagregación tecnológica; el porcentaje resultante es una condición contractual. En fase precontractual el oferente se compromete a cumplirlo; no es puntaje adicional ni parámetro de verificación precontractual.
- Art. 80 y disposición transitoria primera incorporada por Decreto Ejecutivo 461 (30-07-2026): el SERCOP debe actualizar modelos obligatorios; hasta que publique los modelos de transición, se siguen usando los modelos publicados en el Portal según la necesidad.
- Portal SERCOP, sección de modelos: https://portal.compraspublicas.gob.ec/sercop/cat_normativas/nuevos_pliegos
- Modelos de licitación de obras que el portal actualmente muestra como vigentes, con fecha de emisión 21-11-2023: https://portal.compraspublicas.gob.ec/sercop/cat_normativas/licitacion
- Anexos vigentes de la normativa secundaria: https://portal.compraspublicas.gob.ec/sercop/anexos/

**Tratamiento en Presupuesto Ec:** la versión normativa y el valor de referencia deben quedar registrados por expediente. El programa no determina por sí solo si se alcanza un umbral ni sustituye el análisis jurídico/técnico del procedimiento. VAE, producción nacional y desagregación tecnológica son conceptos/campos distintos; no deben mezclarse ni calcularse unos a partir de otros.
