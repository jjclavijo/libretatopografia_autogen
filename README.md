# plano-y-direcciones

Reprocesa libretas de estación total (JobXML de Survey Pro / Trimble, o RW5 de
Carlson SurvCE) recalculando todos los puntos desde las lecturas, y genera DXF.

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
uv run plano-y-direcciones dibujar campo.jxl --fijar-csv estaciones_gnss.csv
```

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
  cli.py
  lectores/     cargar_libreta(ruta) -> (FieldBook, Reductions)
    rw5/        ex rw5_to_jobxml
    coordenadas.py  listados CSV / Excel (GNSS)
  csv_2_dxf.py  script viejo, reemplazado por `plano-y-direcciones csv`
tests/
```

## Tests

```sh
uv run pytest
```
