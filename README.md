# plano-y-direcciones

Reprocesa libretas de estación total (JobXML de Survey Pro / Trimble, o RW5 de
Carlson SurvCE) recalculando todos los puntos desde las lecturas, y genera DXF.

## Instalación

Hace falta [uv](https://docs.astral.sh/uv/). Él se encarga de Python (≥ 3.14)
y de las dependencias:

```sh
git clone https://github.com/jjclavijo/libretatopografia_autogen
cd libretatopografia_autogen
uv sync
uv run plano-y-direcciones --help            # ayuda general
uv run plano-y-direcciones dibujar --help    # opciones de recálculo y DXF
uv run pytest                                # tests
```

Para tener el comando disponible fuera de la carpeta:
`uv tool install .` (después, `plano-y-direcciones ...` directamente).

Prueba rápida con los datos de ejemplo:

```sh
uv run plano-y-direcciones dibujar tests/datos/tres_estaciones.jxl -o prueba.dxf
```

## Uso

```sh
uv run plano-y-direcciones dibujar campo.jxl -o campo.dxf
uv run plano-y-direcciones dibujar campo.rw5                     # el RW5 se traduce en memoria
uv run plano-y-direcciones dibujar campo.jxl --fijar "ET2=2010.5,5003.2,49.87"
uv run plano-y-direcciones calcular campo.rw5 -o puntos.csv       # sin DXF, para revisar
uv run rw5-a-jxl campo.rw5 -o campo.jxl                           # sólo traducir

# Listados de coordenadas (GNSS): mismo estilo, capas GNSS_*
uv run plano-y-direcciones csv gnss.csv -o gnss.dxf
uv run plano-y-direcciones csv crudo.txt --orden PENZD --sep '\s+'
uv run plano-y-direcciones csv puntos.xlsx --col nombre=Pto --col cota=H --agrupar Base
uv run plano-y-direcciones dibujar campo.jxl --csv gnss.csv              # todo en un DXF
uv run plano-y-direcciones dibujar campo.rw5 --fijar-csv gnss.csv --equivalencia ET1=1 --equivalencia ET2=2
uv run plano-y-direcciones csv gnss.csv --capa prisma --forzar-capa      # capas de estación total
uv run plano-y-direcciones calcular campo.rw5 --csv gnss.csv -o todo.csv # libreta + GNSS a CSV

# Filtros, transformación y estilo (todo al final, después de recalcular)
uv run plano-y-direcciones dibujar campo.jxl --codigos BORDE,ARBOL --sin-direcciones
uv run plano-y-direcciones dibujar campo.jxl --transformacion helmert_dia2_a_dia1.py [--inversa]
uv run plano-y-direcciones dibujar campo.jxl --alto-texto 0.1 --decimales 2
```

`--transformacion` toma un archivo `.py` con una función `f(e, n, z)`; sirve
tal cual el código que genera `nbks/helmert.py`.

## Interfaz web (`toposerver`)

```sh
uv run toposerver                                  # abre http://127.0.0.1:8765/
uv run toposerver campo.jxl dia2.rw5 gnss.csv      # arranca con archivos cargados
uv run toposerver --puerto 0 --no-abrir            # puerto libre, sin abrir el navegador
```

Una capa fina sobre la librería (servidor HTTP de la biblioteca estándar +
una página; sin dependencias nuevas). Todo lo que dibuja pasa por las mismas
funciones que el CLI.

- **Archivos apilados**: se suben (botón o arrastrando) libretas `.jxl` /
  `.rw5`, listados `.csv` / `.txt` / `.xlsx` y transformaciones `.py`. Cada
  libreta o listado es una pestaña; en el mapa se superponen, un color por
  archivo. «en el DXF» lo saca o lo pone sin quitarlo.
- **El DXF al lado**: el mapa dibuja las entidades del DXF generado (puntos,
  líneas, textos, con capas que se prenden y apagan). «Descargar DXF» baja
  exactamente ése. Se regenera solo después de cada edición.
- **Opciones del DXF**: el formulario sale del argparse de
  `plano-y-direcciones dibujar` (mismas opciones, mismas ayudas) y muestra la
  línea de comando equivalente. `--csv` / `--fijar-csv` eligen entre los
  listados cargados; `--transformacion` entre los `.py` cargados o código pegado.
- **Estaciones**: tabla con el origen de cada coordenada (forzado / ingresado /
  recalculado / calculado). Se puede reescribir en el JXL la estación y su
  orientación (E, N, Z, azimut o mantener azimut), o agregarla a `--fijar`.
- **Vincular / reorientar** (como `nbks/estacion_desvinculada.py`): «Buscar
  comunes» lista los puntos medidos desde la estación que también están en la
  referencia (otras estaciones del archivo, otros archivos, listados), con la
  diferencia y la *dispersión* de la referencia; se tildan los que entran,
  se elige Helmert (2D rígida, 2D, 3D…) o resección (maqueta, con pesos),
  «Calcular» muestra resumen, residuos y los cambios en el XML sin tocar nada,
  y «Aplicar» reescribe los puntos cargados y regenera. Todo se puede deshacer.
- **Tabla y código**: cada libreta se ve como tabla de puntos o como JobXML (un
  RW5 se ve traducido); de las dos se seleccionan puntos. El XML se puede
  editar a mano. «Descargar JXL» baja la libreta editada.
- **Selección**: clic en el mapa (Ctrl/⌘ suma, Shift+arrastrar en recuadro),
  en la tabla o en el código. La ficha del punto dice de qué archivo, estación
  y registro viene.
- **Líneas de regresión**: con dos o más puntos seleccionados, recta ortogonal
  (o N sobre E) con cota ajustada a lo largo; va al DXF en su propia capa
  (`REGRESION` por defecto) y se recalcula si los puntos se mueven.
- **Extender / Esquina**: las direcciones sin distancia y las regresiones son
  rectas que se eligen en el mapa (en ese modo las direcciones se ven
  prolongadas). «Extender» estira (o recorta) una recta hasta el corte en
  planta con otra; «Esquina» es un fillet de radio 0: las dos hasta el corte,
  con un punto y su nombre en la capa `ESQUINAS`. Cada recta da su cota en el
  corte (con su propia pendiente) y se muestra la diferencia. Las direcciones
  estiradas van a `REL_DIR_EXTENDIDAS`, en el modelspace: los bloques no se
  tocan. Se guarda la operación, no el resultado: si después se vincula una
  estación o se transforma, la esquina se recalcula.

Código: `src/plano_y_direcciones/gui/` (`sesion.py` estado y lógica,
`servidor.py` HTTP, `static/index.html`), y `vincular.py` en la librería.

## Notebooks (marimo)

```sh
uv run marimo edit nbks/rw5_gnss.py    # libreta + GNSS: fijar estaciones, transformar, exportar
uv run marimo edit nbks/helmert.py     # Helmert entre dos archivos -> código para copiar
uv run marimo run nbks/estacion_desvinculada.py   # ejemplo: vincular una estación y corregir el JXL
```

Los tres arrancan con los datos de ejemplo de `tests/datos` (sintéticos, ver
`tests/datos/LEEME.md` y `tests/datos/generar_tres_estaciones.py`).

- **`rw5_gnss.py`**: carga una libreta y un listado GNSS; las coordenadas GNSS
  de las estaciones y orientaciones (con equivalencias de nombres si hace
  falta) van como `estado_inicial` y el resto del GNSS queda como control
  (tabla de diferencias). Tiene una celda `transformacion = None` donde se pega
  el código de `helmert.py`. Exporta DXF y CSV (descarga o carpeta).
- **`helmert.py`**: dos archivos cualesquiera (libreta o listado), puntos
  comunes por nombre o código (con equivalencias y promediando mediciones
  repetidas), se marcan en una tabla los que entran al ajuste (el resto es
  control), residuos con gráfico, y el código de la función para copiar.
- **`estacion_desvinculada.py`**: documento con un ejemplo de tres estaciones
  donde la tercera se plantó con coordenadas supuestas; se vincula con un
  Helmert sobre puntos comunes, se corrigen sus puntos cargados en el JXL y se
  verifica contra la verdad (incluye direcciones sin distancia y una maqueta
  de resección con pesos).

### Listados de coordenadas

`lectores.leer_coordenadas` acepta CSV/TXT/Excel. Las columnas se reconocen
por nombre (`P/Punto/PID/Nombre`, `E/Este/X`, `N/Norte/Y`, `Z/Cota/H`,
`D/Código/Desc/TEXT`; sin importar mayúsculas ni acentos), se fuerzan con
`--col campo=columna`, o se dan por posición con `--orden` cuando no hay
encabezado (si no se reconoce encabezado se asume `PNEZD` con un aviso).
Acepta coma decimal. Las columnas que sobran quedan en `registro['extra']`
(sirven para `filtro`, p.ej. por precisión). Sin cota: se dibuja en z=0 sin
texto de cota.

Los registros tienen el mismo formato que los de la libreta
(`tipo='Coordinates'`), así que se pueden usar como `estado_inicial`
(`coordenadas_a_estado`) para fijar estaciones medidas con GNSS.

**Capas**: por defecto los puntos de un listado van a las capas `GNSS_*`.
Una columna `Tipo` / `Instrumento` / `Método` (o la letra `T` en `--orden`)
puede decir por punto `GNSS` (RTK, GPS...), `Prisma` o `Láser`
(Reflectorless, DR...), y entonces van a las capas `REL_PRISM_*` /
`REL_LAS_*` de estación total. `--capa` / `capa=` cambia el default y
`--forzar-capa` / `dibujar_coordenadas(..., capa=...)` lo impone a todos.

## Transformar y exportar

```python
from plano_y_direcciones.transformar import transformer
from plano_y_direcciones import exportar

t = transformer(helmert_a_b)              # cualquier f(e, n, z) -> (E, N, Z)
dibujo.dibujar_fb_re(fb, re, 'x.dxf', transformer=t)
regs = computo.procesar_libreta(fb, re, transformer=t) + leer_coordenadas('gnss.csv')
exportar.a_csv(regs, 'todo.csv')          # se puede volver a leer con leer_coordenadas
```

El `transformer` devuelve registros nuevos, no modifica los calculados.

## Helmert

```python
from plano_y_direcciones import helmert
from plano_y_direcciones.lectores import cargar_puntos

a = cargar_puntos('dia1.jxl')                    # {nombre: (E, N, Z)}
b = cargar_puntos('gnss.csv')
r = helmert.ajustar(a, b, helmert.pares_comunes(a, b, {'1': 'ET1'}), modo='2D')
print(r.resumen())
print(r.codigo('helmert_dia1_a_gnss'))           # código autocontenido para pegar
```

Modos: `traslacion`, `2D-rigida` (lo de `Compatibles.py`), `2D`, `3D-rigida`,
`3D` (7 parámetros). Se calcula reducido a centroides, sin problemas con
coordenadas Gauss-Krüger. La función generada es un closure sin imports, con
`.inversa`, y sirve con números, arrays o columnas de pandas.

Desde Python / marimo:

```python
from plano_y_direcciones.lectores import cargar_libreta
from plano_y_direcciones import computo, dibujo

fb, re = cargar_libreta('campo.rw5')                        # o .jxl
estaciones, estado = computo.calcular_libreta(fb, re, estado_inicial={'ET2': (e, n, z)})
dibujo.dibujar_fb_re(fb, re, 'campo.dxf', estado_inicial={'ET2': (e, n, z)})
```

## Estado dinámico

Las estaciones se procesan en orden y se va pasando un estado
`{nombre: PuntoEstado(coord, origen, registro_id)}` (ver `estado.py`).
Cuando una estación u orientación es un punto ya calculado en este mismo
reprocesamiento, se usa esa coordenada y no la de `Reductions`.

Prioridad de coordenadas para estación y orientación (`parse.PRIORIDAD`):

1. `forzado`: lo que se pasa en `estado_inicial` / `--fijar`
2. `ingresado`: PointRecord con `Grid` en el FieldBook
3. `recalculado`: calculado en este reprocesamiento
4. `calculado`: `Reductions` del JXL

Puntos medidos más de una vez: gana la primera medición
(`estado.combinar_mediciones`, con un marcador para otras políticas). Las
visuales `BackSight` no aportan al estado.

Filtro y transformer se aplican al final, después de calcular todo.

Pendiente: resección (el único caso en que un cálculo debería reemplazar a un
ingresado).

## Estructura

```
src/plano_y_direcciones/
  parse.py      lectura de registros JobXML
  topo.py       cálculo de observaciones
  estado.py     estado dinámico
  computo.py    reprocesamiento de la libreta
  dibujo.py     DXF (ezdxf)
  transformar.py  aplicar f(e, n, z) a registros
  exportar.py   registros -> CSV / DataFrame
  helmert.py    ajuste y generación de código
  vincular.py   vincular una estación: Helmert / resección -> fijar_estacion (toca el XML)
  cli.py
  gui/          toposerver: sesion.py, servidor.py, static/index.html
  lectores/     cargar_libreta(ruta) -> (FieldBook, Reductions), cargar_puntos(ruta)
    rw5/        ex rw5_to_jobxml
    coordenadas.py  listados CSV / Excel (GNSS)
  csv_2_dxf.py  script viejo, reemplazado por `plano-y-direcciones csv`
nbks/           notebooks marimo
tests/
```

## Tests

```sh
uv run pytest
```
