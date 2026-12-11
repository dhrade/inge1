# Fuentes ecuatorianas e IPCO

## Fuentes registradas

La migración registra referencias para INEC/IPCO, SERCOP/OCDS, CAMICON (rubros y salarios sectoriales) y las cámaras de Guayaquil y Quito. El registro no significa que se hayan descargado o importado sus catálogos completos.

- INEC IPCO: https://www.ecuadorencifras.gob.ec/indice-de-precios-de-la-construccion/
- SERCOP datos abiertos OCDS: https://datosabiertos.compraspublicas.gob.ec/PLATAFORMA/datos-abiertos
- API OCDS: https://datosabiertos.compraspublicas.gob.ec/PLATAFORMA/datos-abiertos/api
- CAMICON rubros referenciales: https://camicon.ec/web/download/rubros-referenciales-julio-septiembre-2026/
- CAMICON salarios sectoriales 2026: https://camicon.ec/web/download/salarios-minimos-sectoriales-camicon-2026/

## Reglas de datos

1. Una adjudicación de SERCOP es un antecedente histórico, no una cotización actual. Antes de compararla se debe homologar descripción, especificación, unidad, cantidad, provincia, fecha, impuestos, transporte y alcance.
2. Los índices IPCO se guardan en `indices_ipco`, no en `precios_referencia`. Son índices de productor/importador para reajuste, no precios unitarios.
3. Los registros provisionales y rectificados deben conservar su estado y período. No se deben mezclar series nacionales y provinciales.
4. CAMICON y las cámaras son fuentes técnicas/gremiales; se debe respetar la licencia y las condiciones de cada publicación. No se copia contenido propietario o de suscripción sin autorización.
5. La base de fuentes se registra vacía de precios e índices. Solo se incorporan datos cuando se disponga del archivo oficial verificable y su trazabilidad.

## Importación de índices IPCO

El módulo `core.fuentes_ecuador` acepta CSV UTF-8 exportado de la hoja oficial con encabezados:

`codigo_serie;denominacion;periodo;nivel_geografico;indice;pagina_ref;notas`

El período debe ser AAAA-MM. Los valores se guardan como índices numéricos, con fuente y documento, sin modificar materiales, equipos, APU ni presupuestos. La importación es idempotente por código de serie, período y nivel geográfico.

## Próxima carga de datos

- Descargar y verificar las hojas oficiales INEC de IPCO nacional, provincial y componentes no principales.
- Obtener los archivos CAMICON autorizados para uso interno y registrar edición/ciudad.
- Descargar los datasets OCDS/SERCOP por año y tipo de contratación; extraer adjudicaciones de obra con unidad y cantidad verificables.
- Mantener importación como referencias pendientes hasta homologación y revisión humana.
