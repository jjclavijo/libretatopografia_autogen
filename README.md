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
```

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
tests/
```

## Tests

```sh
uv run pytest
```
