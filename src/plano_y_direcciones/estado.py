"""
Estado dinámico del reprocesamiento de una libreta.

El estado es un dict {nombre_de_punto: PuntoEstado}. Se pasa explícitamente
por las funciones de cálculo (al estilo de una state monad): cada paso recibe
un estado y devuelve uno nuevo, sin mutar el anterior.

Sirve para que, cuando una estación (o su orientación) es un punto que ya
calculamos en este mismo reprocesamiento, se use esa coordenada y no la de
Reductions, que es la que calculó la colectora y puede estar desactualizada.
"""

from typing import NamedTuple, Mapping

# Orígenes posibles de una coordenada en el estado. Ver parse.PRIORIDAD.
FORZADO = 'forzado'          # vino de estado_inicial
RECALCULADO = 'recalculado'  # lo calculamos nosotros


class PuntoEstado(NamedTuple):
    coord: tuple            # (E, N, Z)
    origen: str             # FORZADO | RECALCULADO
    registro_id: str = None # ID del PointRecord que lo originó (None si forzado)


Estado = Mapping[str, PuntoEstado]


def estado_desde_coords(coords: Mapping[str, tuple] | None) -> dict:
    """
    Arma un estado inicial a partir de {nombre: (E, N, Z)}.
    Estas coordenadas tienen prioridad sobre todo lo demás (incluso
    sobre las ingresadas en la libreta): es la forma de "modificar" una
    estación sin tocar el JXL.
    """
    if not coords:
        return {}
    return {str(n): PuntoEstado(tuple(map(float, c)), FORZADO)
            for n, c in coords.items()}


# ---------------------------------------------------------------------------
# Política para puntos medidos más de una vez.
#
# MARCADOR: acá se decide qué hacer cuando un punto ya está en el estado y
# aparece otra medición. Por ahora sólo 'primera'. Ideas para después:
#   'ultima'   -> se queda con la última medición
#   'promedio' -> acumular mediciones y promediar (el estado tendría que
#                 guardar la lista de mediciones, no sólo la coordenada)
#   'menor_distancia', 'por_clasificacion', ...
# ---------------------------------------------------------------------------
POLITICA_DEFAULT = 'primera'


def combinar_mediciones(previo: PuntoEstado, nuevo: PuntoEstado,
                        politica: str = POLITICA_DEFAULT) -> PuntoEstado:
    if previo.origen == FORZADO:
        # Lo que fija el usuario nunca se pisa.
        return previo
    if politica == 'primera':
        return previo
    raise NotImplementedError(f"Política de mediciones repetidas no implementada: {politica!r}")


def registro_a_punto(registro: dict) -> PuntoEstado | None:
    """
    Decide si un registro (salida de computo.generar_registro) aporta una
    coordenada al estado. Devuelve None si no aporta.
    """
    if registro.get('tipo') != 'DirectReading':
        return None                     # AngleOnly, KeyedIn, etc.
    if registro.get('clasificacion') == 'BackSight':
        return None                     # la visual de control a la orientación no redefine el punto
    if 'estacion_id' not in registro:
        return None                     # no es una medición desde una estación
    c = registro.get('coordenada')
    if c is None or any(v is None for v in c):
        return None
    return PuntoEstado(tuple(c), RECALCULADO, registro.get('id'))


def actualizar_estado(estado: Estado, registro: dict,
                      politica: str = POLITICA_DEFAULT) -> dict:
    """
    El 'bind': devuelve un estado NUEVO con lo que aporta el registro.
    """
    nuevo = registro_a_punto(registro)
    if nuevo is None:
        return estado
    nombre = registro['nombre']
    if nombre in estado:
        elegido = combinar_mediciones(estado[nombre], nuevo, politica)
        if elegido is estado[nombre]:
            return estado
        return estado | {nombre: elegido}
    return estado | {nombre: nuevo}


def coordenadas(estado: Estado) -> dict:
    """{nombre: (E, N, Z)} para inspeccionar / exportar el estado."""
    return {n: p.coord for n, p in estado.items()}
