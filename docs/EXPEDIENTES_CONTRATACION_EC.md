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

## Migración

La migración crea `expedientes_contratacion` y `requisitos_contratacion`, con borrado en cascada al eliminar el proyecto o expediente. No modifica tablas ni datos de presupuestos existentes.

## Intercambio de checklist

La ventana permite importar y exportar requisitos mediante CSV compatible con Excel, con codificación UTF-8 con BOM. También genera una plantilla vacía. Columnas: fase, requisito, detalle, exigido_en_pliego, fuente, archivo_referencia, fecha_limite, observaciones y orden.

La importación agrega filas sin borrar las existentes y valida el archivo antes de guardar. Si una fila falla, la operación completa se revierte. La plantilla se entrega vacía deliberadamente: los requisitos deben copiarse del pliego y documentos aplicables, no se asumen como formularios oficiales de SERCOP.
