<!--
SPDX-License-Identifier: GPL-3.0-or-later
Copyright (C) 2026 Marco Sumari (IngePresupuestos, obra original)
-->

# Presupuesto Ec

**Software de presupuestos de obra civil para Ecuador** — nativo y multiplataforma
(Windows · Linux · macOS 12 y 13).

**Licencia:** [GPL-3.0-or-later](LICENSE) — software libre.

> **Origen.** Presupuesto Ec es un derivado de
> [IngePresupuestos](https://github.com/ingelibre/ingepresupuestos), de Marco Sumari,
> publicado bajo GPL-3.0-or-later. Se conservan los avisos de autoría originales.

> **Estado: en adaptación a Ecuador.** Se está reemplazando lo propio de Perú
> (INEI, IGV, UBIGEO, bases de precios en soles…) por su equivalente ecuatoriano
> (INEC, IVA, SBU, cargas del IESS…). La documentación de abajo es heredada y
> todavía describe partes del programa original.

**Asistente Yayo (opcional).** Las funciones de IA están apagadas por defecto y solo
funcionan si el usuario configura su propio proveedor (Configuración → Asistente Yayo).

---

![Pantalla de Proyectos de IngePresupuestos](docs/images/proyectos.png)

## ¿Qué hace?

- **Presupuestos** con árbol jerárquico, sub-presupuestos, **ACU** (Análisis de Costos Unitarios) editable y precios por proyecto. Cada proyecto guarda sus propios precios; el botón **«Precios del catálogo»** muestra cuáles cambiaron en el catálogo y deja elegir cuáles traer, con vista previa.
- **Catálogo de insumos** y **biblioteca de costos unitarios** reutilizables entre proyectos, con edición y duplicado de insumos sin salir del ACU.
- **Precios referenciales por fuente y ubicación**: registra observaciones de INEC/IPCO, cámaras y gremios, publicaciones, proveedores y cotizaciones; conserva ciudad, provincia, fechas, IVA, unidad, especificación y documento de respaldo. Las referencias no sustituyen el precio activo hasta que el usuario las verifica y aplica. Los presupuestos existentes conservan sus propios precios.
- **Biblioteca de construcción ampliable**: tipos de obra y especialidades configurables (edificaciones, vías y pavimentos, canalizaciones y redes, cerramientos, movimiento de tierras, obras civiles e infraestructura). Incluye especialidades iniciales como acabados y carpintería, mobiliario y equipamiento; el usuario puede crear nuevas categorías sin modificar el código.
- **Cronograma**: **Gantt** interactivo con ruta crítica (CPM), exporta a MS Project (XML), colores por nivel, Valorizado, **Curva S** y Adquisiciones.
- **Ida y vuelta con Microsoft Project**: exporta el cronograma como XML, edítalo en Project y el botón **«Desde Project»** trae las duraciones y predecesoras que cambiaron, mostrando los cambios antes de aplicarlos. Cada partida viaja con su identificador, así que las dependencias se traducen a la numeración correcta.
- **Control de Obra**: requerimientos, almacén/kárdex, cuaderno de obra, valorizaciones con reajuste por fórmula polinómica y curva S real (programado vs reprogramado vs real).
- **Hoja de Metrados** con soporte de **acero** (diámetros peruanos, NTP 341.031 / ASTM A615).
- **Fórmula polinómica de Ecuador** conforme a la LOSNCP y su Reglamento vigente (arts. 380-391), basada en las fórmulas y cuadrillas tipo del contrato, con índices IPCO/INEC o referencias calificadas para los componentes que no tengan índice publicado.
- **13 reportes** consistentes en **PDF · Excel · ODS · Word · ODT**, con formato configurable: logo y razón social, márgenes, tamaño del texto, encabezado y pie, y **esquemas de colores para los títulos** de fábrica o propios.
- **Importadores nativos**: archivos `.prs`, bases `.sqlite`, copias de seguridad `.bak`/`.bkf`/`.S2K` (vía IngeConverter), ficheros `.bc3` (FIEBDC-3: presupuestos y bases de precios), Excel, IFC y `.db` nativo.
- **Asistente IA (Tuxia)** con la clave del propio usuario —Groq, Gemini y OpenRouter tienen plan gratuito; Ollama corre sin internet— y **«Sugerir partidas»** con búsqueda semántica local (RAG). Sin clave, el asistente sigue respondiendo con análisis locales del proyecto.

Las novedades de cada versión están en [Releases](https://github.com/ingelibre/ingepresupuestos/releases); la 3.0.8, la 3.0.10, la 3.0.12 y la 3.0.14 (septiembre de 2026) salieron de las observaciones que envió un usuario, David Ramos López, la 3.0.16 de los reportes de los usuarios que llegaron desde Colombia y el resto de Latinoamérica, y la 3.0.18 (octubre de 2026) de los pedidos que llegaron desde España, Brasil, Uruguay y Chile.

## Fuentes de precios de construcción

El módulo de referencias distingue entre el precio activo del catálogo y las observaciones externas. Una misma partida de material, mano de obra, equipo o servicio puede tener varias referencias de distintas fuentes y ciudades. La comparación se limita al mismo recurso, unidad y moneda; no se promedian automáticamente precios de especificaciones diferentes.

Tipos de fuentes que se pueden registrar:
- Oficiales y estadísticas: INEC/IPCO y otras entidades públicas.
- Gremiales: CAMICON y cámaras provinciales o cantonales de construcción.
- Publicaciones técnicas y revistas especializadas.
- Proveedores, cotizaciones, facturas y listas comerciales.
- Estudios académicos y documentos institucionales.

Cada registro conserva procedencia, fecha de consulta/publicación, vigencia, ciudad, provincia, IVA, especificación y referencia documental. Los registros nuevos quedan pendientes de verificación. Solo una referencia marcada como verificada puede aplicarse al catálogo; al hacerlo se registra el cambio en el historial existente. No se descargan ni copian automáticamente bases de datos sujetas a membresía, licencia o derechos de terceros: se debe contar con autorización y conservar el documento o referencia de origen.

### Plantilla de importación de precios y APU

Desde el catálogo de insumos se puede generar **Plantilla precios / APU**. El archivo contiene tres hojas:
- `PRECIOS`: referencias de materiales, mano de obra, equipos y servicios, con fuente, ciudad, unidad, precio, fechas, IVA y documento.
- `APU`: cabecera del análisis referencial, con código, descripción, unidad, rendimiento y procedencia.
- `APU_DETALLE`: componentes, cantidades, cuadrilla y precio referencial de cada recurso.

Después se utiliza **Importar precios / APU Excel**. La aplicación valida las filas y presenta un resumen antes de guardar. Las filas válidas se incorporan aunque existan otras filas con errores; estas últimas se informan para corregirlas. Los recursos se enlazan al catálogo solo cuando el código y el tipo identifican un único recurso; si no, se conserva la descripción y el código de origen sin forzar una asociación.

Los APU externos se consultan en **Consultar APU referenciales** y se conservan en una biblioteca separada de la biblioteca de APU activa. No se importan a la producción automáticamente ni se recalculan con los precios actuales. Para utilizar un APU como base de trabajo, se requiere una etapa posterior de revisión y conversión explícita.

## Instalación

Descárgalo desde **https://ingepresupuestos.com**:

- **Windows** — instalador `.exe` o desde la **Microsoft Store**.
- **Linux** — AppImage o Flatpak.
- **macOS** — próximamente.

## Ejecutar desde el código fuente

Requiere **Python 3.11+**.

```bash
git clone https://github.com/ingelibre/ingepresupuestos.git
cd ingepresupuestos
python3 -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
python3 main.py
```

> **Linux:** para exportar ODT/ODS se usa LibreOffice headless (`sudo apt install libreoffice`). Para importar archivos `.prs`: `sudo apt install -y mdbtools`.

## Tecnología

| Capa | Tecnología |
|------|-----------|
| Interfaz | PySide6 6.11 (Qt 6) |
| Backend | Python 3 puro |
| Base de datos | SQLite 3 |
| Reportes | QTextDocument + QPdfWriter · python-docx · openpyxl · LibreOffice (ODT/ODS) |

## Qué incluye

**Todo.** No hay versión de pago, ni funciones bloqueadas, ni período de prueba,
ni registro: proyectos, presupuestos, ACU, cronograma Gantt con ruta crítica y
sincronización con MS Project, metrados, fórmula polinómica con índices IPCO/INEC al
día, Control de Obra completo, los 13 reportes en todos sus formatos (PDF ·
Excel · ODS · Word · ODT · MS Project) con formato y colores configurables, los
importadores de `.prs`, `.sqlite`, `.bak`, `.bc3`, Excel, IFC y `.db`, y el asistente IA
con la clave del propio usuario.

Si el programa te sirve y estás en condiciones de aportar, eso es lo que lo
mantiene vivo: <https://ingepresupuestos.com/apoyar>

## Contribuir

Ver [CONTRIBUTING.md](CONTRIBUTING.md). Los reportes de errores y las ideas se
agradecen tanto como el código, y no requieren firmar nada. Para enviar código
hace falta aceptar el [CLA](CLA.md) una sola vez.

## Reportar un problema

Bugs y sugerencias a ing.sumari@gmail.com o en [GitHub](https://github.com/ingelibre/ingepresupuestos/issues).

## Licencia

IngePresupuestos es **software libre**: puedes usarlo, estudiarlo, modificarlo y
redistribuirlo bajo los términos de la **Licencia Pública General de GNU, versión 3
o posterior**. Se distribuye sin ninguna garantía; ver [LICENSE](LICENSE) para el
texto completo y [THIRD-PARTY-NOTICES.txt](THIRD-PARTY-NOTICES.txt) para los
componentes de terceros.

© 2026 Marco Sumari


## Catálogos de recursos de Ecuador

La base de datos mantiene catálogos específicos por familia: `catalogo_materiales`,
`catalogo_mano_obra`, `catalogo_equipos` y `catalogo_servicios`. Cada tabla
conserva sus campos propios y comparte el identificador del recurso para que los
APU y presupuestos existentes mantengan sus relaciones. La tabla `recursos`
permanece temporalmente como registro de compatibilidad para las funciones
heredadas; los cambios realizados desde la aplicación se sincronizan a las tablas
específicas mediante triggers SQLite. La migración es automática, idempotente y
no elimina ni modifica los IDs históricos.

Los precios pueden quedar pendientes (cero o vacío según el flujo de importación)
y completarse posteriormente. El código IPCO es opcional porque el INEC no publica
un índice para todos los recursos. Las tablas específicas permiten ampliar datos
propios de cada familia, como cargo y salario de mano de obra o tarifa horaria,
rendimiento y capacidad de equipos.
