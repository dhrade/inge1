# Clasificación CPC del SERCOP en Presupuesto Ec

## Criterio de diseño

La clasificación CPC no es obligatoria para cada rubro de obra. Un rubro de la
biblioteca puede permanecer sin CPC y seguir utilizándose en presupuestos
públicos o privados. La asociación se registra únicamente cuando corresponda
según el objeto de contratación, el nivel de clasificación y las reglas del
procedimiento.

La relación está separada de la descripción, unidad, APU y precio del rubro.
Asociar o retirar un CPC no modifica costos, cantidades, análisis ni presupuestos
ya elaborados. El modelo permite más de una asociación cuando sea necesario,
pero no obliga a asignar varios códigos.

## Uso en la aplicación

En **Biblioteca de Costos Unitarios → CPC SERCOP** se puede:

- Buscar códigos por código o descripción.
- Importar un catálogo oficial en CSV, XLSX o XLSM.
- Registrar un código manualmente, dejando constancia de que debe verificarse.
- Asociar uno o varios códigos al rubro seleccionado.
- Retirar una asociación sin borrar el rubro ni el código del catálogo.

## Formato de importación

El archivo debe tener encabezados en la primera fila. Se aceptan estos nombres:

| Campo | Encabezados admitidos |
|---|---|
| Código | `codigo`, `cpc`, `codigo_cpc`, `codigo_producto` |
| Descripción | `descripcion`, `denominacion`, `nombre` |
| Nivel | `nivel`, `nivel_jerarquico` |
| Código padre | `codigo_padre`, `padre` |

Ejemplo CSV separado por punto y coma:

```csv
codigo;descripcion;nivel;codigo_padre
<CODIGO_OFICIAL>; <DESCRIPCION_OFICIAL>; <NIVEL>; <CODIGO_PADRE>
```

Los valores entre signos angulares son marcadores de posición, no códigos CPC
reales. Se debe usar el archivo vigente publicado por el SERCOP y conservar su
versión/fecha de publicación. La importación actualiza los códigos recibidos,
pero no elimina los códigos anteriores que no aparezcan en el nuevo archivo;
así se preservan asociaciones históricas.

## Alcance y cautelas

El módulo guarda el catálogo y la asociación rubro–CPC. No determina por sí
solo el CPC del objeto contractual, no decide si un código es exigible y no
calcula automáticamente VAE ni desagregación tecnológica. Esos controles
dependen del procedimiento, pliego y normativa aplicable y se desarrollarán
como parte del módulo de contratación pública. No se precargan códigos ni
porcentajes no verificados.
