# Contexto para trabajar en plano-y-direcciones

Leé esto primero. Resume qué hace el programa, cómo está armado, qué se
decidió y qué falta. El README tiene el uso (CLI, notebooks, API).

## Qué es

Herramienta de Javier Clavijo para **reprocesar libretas de estación total**
(JobXML `.jxl` de Survey Pro / Trimble y `.rw5` de Carlson SurvCE) recalculando
todos los puntos desde las lecturas crudas, y generar **DXF con su estilo**
(bloques por estación, capas por instrumento, textos de nombre / código / cota).
También dibuja listados de coordenadas (GNSS), ajusta Helmert entre
levantamientos y exporta a CSV. Se usa sobre todo desde **notebooks marimo**
(ver `mas_notebooks/` en el proyecto: así trabaja él).

Todo el procesamiento del JXL es código propio (`parse.py`, `computo.py`,
`topo.py`); la única librería para XML es lxml. El conversor RW5 → JobXML
era un proyecto aparte (`rw5_to_jobxml`) y ahora es `lectores/rw5/`.

## Cómo levantarlo en una sesión nueva

**Repo**: https://github.com/jjclavijo/libretatopografia_autogen (rama
`main`). Clonarlo es lo más directo; trae historial y todos los datos.

El código está en el proyecto bajo `topo/` (misma estructura que el repo).
Si Javier adjunta el zip del repo, usar eso (trae historial git y todos los
datos de prueba). Si no, recrear los archivos de `topo/` en disco respetando
las rutas (sin el prefijo `topo/`).

```sh
uv sync                 # requiere Python >= 3.14 (uv lo baja)
uv run pytest           # 68 tests, ~7 s
uv run toposerver       # GUI web
uv run marimo edit nbks/rw5_gnss.py
```

- Si `uv sync` no llega a PyPI: en este entorno `pypi.org` está en `NO_PROXY`
  y la resolución directa falla; sacarlo de `NO_PROXY`/`no_proxy` para que
  pase por el proxy.
- **Datos de prueba que NO están en el proyecto** (sólo en el zip):
  `tests/datos/alto_avellaneda_SO.JXL` (1,2 MB, JXL real con Reductions; lo
  usan los tests que comparan contra la colectora) y `tests/datos/estacion.rw5`.
  Sin el JXL fallan esos tests; el resto corre. En el proyecto están
  `tests/datos/Completo.rw5` y `gnss_ejemplo.csv` (sintético, ver `LEEME.md`),
  y el ejemplo sintético de tres estaciones: `tres_estaciones.jxl` (con
  Reductions como las de la colectora), `tres_estaciones.rw5`,
  `tres_estaciones_verdad.csv` y su generador `generar_tres_estaciones.py`
  (semilla fija; si se cambia el conversor RW5, regenerar).
  La copia de `Completo.rw5` del proyecto está en UTF-8 (el original, en el
  zip, es latin-1 como lo escribe SurvCE); sólo cambia el `°` de los
  comentarios, que el lector ignora.
- `data/ini.dxf` es la plantilla del dibujo (configuración: puntos `PDMODE 35`
  `PDSIZE 0.05`, ángulos topográficos DMS con 0 al norte y sentido horario,
  texto STANDARD Romans ancho 0.85, **unidades metros**, `NAVVCUBEDISPLAY 0`).
  Sin capas ni bloques propios: las capas las crea `dibujo.iniciar_dibujo()`.
  `data/template.JXL` es la cabecera que se usa al convertir RW5.

## Mapa del código (`src/plano_y_direcciones/`)

| módulo | qué hace |
|---|---|
| `parse.py` | Lee registros JobXML: lecturas (`lectura_a_hvdPkt`), prismas, datos de estación y orientación (`buscar_datos_estacion`), orientación del limbo (`calcular_asol`), prioridad de coordenadas (`PRIORIDAD`, `coord_preferida`), índice por ID (`registro_por_id`). |
| `topo.py` | Geometría: ángulos + distancia → ΔE ΔN ΔZ; direcciones. |
| `estado.py` | Estado dinámico `{nombre: PuntoEstado(coord, origen, registro_id)}` y política de mediciones repetidas. |
| `computo.py` | Recalcula la libreta: `generar_registro`, `calcular_libreta` (estación por estación pasando el estado), `aplicar_salida` (filtro + transformer), `procesar_libreta` (lista plana, API vieja), `puntos_de_libreta`, `estaciones_y_orientaciones`. |
| `dibujo.py` | DXF con ezdxf: `iniciar_dibujo`, closures por capa (`closure_puntos` y sus variantes prisma / láser / GNSS / dir / bolitas), `dibujar`, `dibujar_bolas`, `dibujar_fb_re`, `dibujar_coordenadas`, `agregar_coordenadas`, `dibujar_csv`. |
| `transformar.py` | `transformer(f)`: aplica `f(e, n, z)` a `coordenada`, `salida`, `llegada` de un registro **sin mutarlo**. `componer`, `traslacion`. |
| `helmert.py` | `ajustar` (traslación, 2D-rígida, 2D, 3D-rígida, 3D), `pares_comunes`, `residuos`, `Resultado.codigo()` → código autocontenido para pegar. |
| `exportar.py` | Registros → CSV / DataFrame (`a_csv`, `a_dataframe`); el CSV se puede releer con `leer_coordenadas`. |
| `lectores/__init__.py` | `cargar_libreta(ruta)` → `(FieldBook, Reductions)` para `.jxl` / `.rw5`; `cargar_puntos(ruta)` → `{nombre: (E, N, Z)}` de libreta o listado (por nombre o código, promediando). |
| `lectores/coordenadas.py` | Listados CSV / TXT / Excel: columnas por alias o por `orden` (`PNEZD`...), coma decimal, columna de instrumento → capa, `coordenadas_a_estado`, `parse_equivalencias`. |
| `lectores/rw5/` | RW5 → JobXML (`rw5_a_jobxml`, `leer`). |
| `cli.py` | `plano-y-direcciones` con `dibujar`, `calcular`, `csv`, `rw5-a-jxl` (y `rw5-a-jxl` suelto). La ayuda (`--help`) explica recálculo, capas y opciones; `dibujar`/`calcular` tienen filtros por código, `--sin-direcciones`, `--transformacion ARCHIVO.py[:FUNCION]` (el código de `helmert.py`), y `dibujar`/`csv` alto de texto y decimales. Tests en `tests/test_cli.py`. |
| `vincular.py` | Funciones del notebook `estacion_desvinculada.py` pasadas a la librería (por `station_id`): `coords_por_estacion`, `referencia`, `comunes_con_el_resto`, `fijar_estacion` (**único punto que toca el XML**; `azimut_orientacion=None` traslada la orientación), `vincular_por_helmert` (con `solo_calcular`), `observaciones_de_estacion`, `reseccion` (maqueta), `aplicar_reseccion` (azimut = ω + lectura a la orientación), `rayos_por_nombre`, `interseccion`. |
| `gui/` | `toposerver` (`uv run toposerver`). `sesion.py`: archivos apilados (libretas con historial para deshacer, listados, transformaciones .py), opciones = las de `dibujar` sacadas del argparse (`describir_opciones`), arma un `argparse.Namespace` y usa `cli._fijar/_filtro/_cargar_transformacion/_configurar_dibujo` (restaura `dibujo.CONFIG` después), un bloque por estación y por archivo, `calcular_con_detalle` (= `calcular_libreta` + origen de cada estación), referencias para vincular con *dispersión*, líneas de regresión (`ajuste_linea`), operaciones *extender* / *esquina* (fillet radio 0) entre rectas `dir:<clave>` / `reg:<id>` (`cortar`, `aplicar_operacion`; se guardan como operación y se reaplican en orden en cada DXF, en `_geometria`), XML con líneas de cada registro. `servidor.py`: `http.server` de la biblioteca estándar, API JSON. `static/index.html`: una página sin dependencias (canvas). Tests en `tests/test_gui.py`. |
| `csv_2_dxf.py`, `gen_test.py` | Viejos, ver pendientes. |

Notebooks en `nbks/`: `rw5_gnss.py` (libreta + GNSS: fijar estaciones,
control, transformar, exportar) y `helmert.py` (widget de Helmert entre dos
archivos que devuelve el código de la función). (`el_ejemplo.py`, viejo y con
datos faltantes, se sacó del repo; sigue en el historial.)

`estacion_desvinculada.py` es un notebook-documento con el ejemplo de tres
estaciones: E3 se plantó con coordenadas y orientación supuestas (puntos
cargados 300 y 301), se vincula con un Helmert 2D rígido sobre los puntos
comunes y se **reescriben 300 y 301 en el FieldBook**; al recalcular todo cae
en su lugar y las direcciones sin distancia de las tres estaciones se cortan
en A1 y T1. Tiene una **maqueta de resección** por ajuste planimétrico con
pesos (direcciones / distancias). Sus funciones (`coords_por_estacion`,
`comunes_con_el_resto`, `fijar_estacion`, `vincular_por_helmert`,
`reseccion`, `interseccion`) son la propuesta de un futuro `vincular.py`:
`fijar_estacion` es el único punto que toca el XML. Javier tiene en otro
proyecto un ajuste planimétrico que le resulta intuitivo: la resección
definitiva debería salir de ahí, con la misma interfaz `(E, N, Z, ω)`.
`tests/test_tres_estaciones.py` corre el notebook con JXL y con RW5.

### Flujo

```
archivo .jxl/.rw5 ─ lectores.cargar_libreta ─> (fb, re)
   └─ computo.calcular_libreta(fb, re, estado_inicial) ─> [(station_id, registro_estacion, [registros])], estado
        └─ computo.aplicar_salida(filtro, transformer) ─> dibujo.* / exportar.*
listado .csv ─ lectores.leer_coordenadas ─> registros tipo 'Coordinates' (mismo formato)
```

### Registro (dict)

`id, tipo ('DirectReading' | 'AngleOnly' | 'Coordinates'), nombre, codigo,
estacion, estacion_id, orientacion_id, clasificacion ('Normal' | 'BackSight'),
coordenada [E, N, Z], prisma ('CustomPrism' | 'DRTarget'), Hprisma`; los
`AngleOnly` tienen `salida` / `llegada` (estación y un punto a 1 m en la
dirección) en lugar de `coordenada`; si falla, `error`. Los de listado tienen
`capa`, `origen`, `extra` (columnas sobrantes) y `grupo`.

## Decisiones (no cambiar sin hablarlo)

- **Romper lo menos posible**: lo nuevo entra con parámetros opcionales; sin
  ellos todo se comporta como antes. Se verificó que el recálculo sin estado
  da los 1156 registros del JXL de prueba idénticos al código original, y a
  menos de 0,14 mm de Reductions.
- **Estado dinámico** (tipo state monad): se pasa explícito y nunca se muta
  (`estado | {...}`). Prioridad para estación y orientación:
  `forzado` (estado_inicial) > `ingresado` (Grid en el FieldBook) >
  `recalculado` > `calculado` (Reductions). "Ingresado" = cargado en la
  estación. El único caso legítimo de cálculo sobre ingresado es la
  **resección** (no implementada).
- **Mediciones repetidas**: gana la primera (`estado.combinar_mediciones`,
  marcador para otras políticas: última, promedio...). Las visuales
  `BackSight` no aportan al estado.
- **Filtro y transformación son el último paso**: un punto filtrado igual
  sirve como estación u orientación.
- **Transformer no muta** (los registros calculados se reusan, sobre todo en
  marimo). Los notebooks viejos mutaban; el nuevo devuelve copias.
- **Caché por cálculo** (`cache` dict en `calcular_libreta`): índice por ID y
  datos de estación del XML. Bajó un JXL de 25 s a 0,4 s con resultado idéntico.
- **lxml smart strings**: `xpath(.../text())` devuelve strings que referencian
  el árbol y rompen marimo; convertir con `str()` / usar `findtext`.
- **RW5**: un `OC` de un punto no visto antes se escribe como KeyedIn
  (ingresado); si ya se midió, no (lo calcula el estado). IDs a partir del
  último de la cabecera de la plantilla.
- **Listados**: capa GNSS por defecto; columna Tipo/Instrumento → GNSS,
  PRISMA o LASER (capas de estación total); se puede forzar.
- **Helmert**: reducido a centroides (sirve con Gauss-Krüger). El código
  generado no tiene imports y la auxiliar se llama `_hacer_transformacion`,
  que en marimo queda privada de la celda (se pueden pegar varias).
- Todo en castellano (nombres, mensajes, docs).

## Pendientes y problemas conocidos

- **Resección**: sigue siendo la maqueta del notebook (ahora en
  `vincular.reseccion`, la usa la GUI); la definitiva sale del ajuste
  planimétrico del otro proyecto, misma interfaz `(E, N, Z, ω)`.
  `vincular.py` ya está en la librería; falta orientación por azimut (sin
  punto cargado), manejo (no sólo aviso) de puntos compartidos entre
  estaciones y actualizar Reductions.
- **GUI**: una sesión por proceso, en memoria (se pierde al cerrar; lo que
  importa se descarga: DXF y JXL editado). Los textos del mapa se corren en
  pantalla por capa para que se lean (en el DXF están en el punto). Las
  líneas de regresión se guardan por clave de punto (`archivo:ID`).
- **Direcciones sin distancia en el DXF**: se dibujan como un tramo de 1 m
  desde la estación. En la GUI se pueden llevar hasta el corte con otra recta
  (Extender / Esquina, capa `REL_DIR_EXTENDIDAS`); desde el CLI todavía no.
- Corregido (dic 2026): en el conversor RW5 un `LS` entre `OC` y `BK` no
  aplicaba la altura de reflector a la orientación (las `BD` quedaban con
  altura 0).
- **Rotación de textos de dirección** (`dibujo.closure_dir`): usa
  `atan2(dx, dy)` en radianes (azimut desde el norte) pero DXF espera grados
  antihorarios desde el eje X. Los textos salen mal orientados.
- `gen_test.py` está roto (desempaqueta 3 valores de `se_nueva_estacion`, que
  devuelve 4). Lo mismo los notebooks viejos que usan esa API.
- `csv_2_dxf.py` quedó obsoleto (reemplazado por `plano-y-direcciones csv`)
  y tiene la plantilla con ruta fija.
- `dibujar_bolas` imprime cada registro (`print(i)`), heredado.
- Política de repetidas: sólo `primera`.
