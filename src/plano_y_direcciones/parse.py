from lxml.etree import Element
# from lxml import etree #se necesita para hacer dumps

import numpy as np

def maybe_float(record: Element, tag:str):
    """
    Para leer un float o None dentro de un registro
    del xml. La lógica es como en Haskell 
    """

    maybe_float = record.find('.//{}'.format(tag))
    fl = None if maybe_float is None else \
                None if maybe_float.text is None else float(maybe_float.text)

    return fl

def lectura_a_hvdPkt(pointRecord: Element):
    """
    Extrae información de un registro de punto (una lectura adelante).

    Por ejemplo: 

		<PointRecord ID="00000016" TimeStamp="2026-09-08T15:34:47">
			<Name>7</Name>
			<Code>blAck</Code>
			<Method>DirectReading</Method>
			<SurveyMethod>Fix</SurveyMethod>
			<Classification>Normal</Classification>
			<Deleted>false</Deleted>
			<Circle>
				<HorizontalCircle>355.495479</HorizontalCircle>
				<VerticalCircle>86.491875</VerticalCircle>
				<EDMDistance>30.48690000000</EDMDistance>
				<Face>Face1</Face>
				<HorizontalCircleStandardError>0.001389</HorizontalCircleStandardError>
				<VerticalCircleStandardError>0.001389</VerticalCircleStandardError>
				<EDMDistanceStandardError>0.00206097380</EDMDistanceStandardError>
			</Circle>
			<StationID>0000000a</StationID>
			<BackBearingID>0000000c</BackBearingID>
			<TargetID>00000012</TargetID>
		</PointRecord>

    y de acá saca:
        -ángulo horizontal.
        -ángulo vertical.
        -distancia (si está).
        -id del registro de prisma.
        -id del registro de estacion.
        -id del registro de orientación.
    """
    # Todas las lecturas tienen ángulos (las KeyedIn no)
    maybe_horizontal = pointRecord.find('.//HorizontalCircle')
    horizontal = None if maybe_horizontal is None else \
                 None if maybe_horizontal.text is None else float(maybe_horizontal.text)

    maybe_vertical = pointRecord.find('.//VerticalCircle')
    vertical = None if maybe_vertical is None else \
               None if maybe_vertical.text is None else float(maybe_vertical.text)

    maybe_distancia = pointRecord.find('.//EDMDistance')
    distancia = None if maybe_distancia is None else \
                None if maybe_distancia.text is None else float(maybe_distancia.text)
    
    maybe_prisma = pointRecord.find('.//TargetID')
    prisma = None if maybe_prisma is None else maybe_prisma.text

    maybe_estacion = pointRecord.find('.//StationID')
    estacion = None if maybe_estacion is None else maybe_estacion.text

    maybe_orientacion = pointRecord.find('.//BackBearingID')
    orientacion = None if maybe_orientacion is None else maybe_orientacion.text

    return horizontal, vertical, distancia, prisma, estacion, orientacion

def prisma_a_PkhTipo(targetRecord: Element):
    """
    extrae Constante, Altura y Tipo de prisma de un registro target.
    """

    constante = maybe_float(targetRecord,'PrismConstant')
    altura = maybe_float(targetRecord,'TargetHeight')

    maybe_tipo = targetRecord.find('.//PrismType')
    tipo = None if maybe_tipo is None else maybe_tipo.text

    return constante,altura,tipo

# Orden en que se eligen las coordenadas de una estación / orientación
# cuando hay más de una fuente:
#   forzado     -> estado_inicial (lo pone el usuario, reemplaza todo)
#   ingresado   -> PointRecord con Grid en el FieldBook (cargado en la estación)
#   recalculado -> calculado por nosotros en este reprocesamiento (estado)
#   calculado   -> Reductions del JXL (lo que calculó la colectora, puede estar viejo)
# TODO: resección. Es el único caso en que un cálculo debería poder
# reemplazar a un ingresado.
PRIORIDAD = ('forzado', 'ingresado', 'recalculado', 'calculado')

def coord_preferida(fuentes: dict, prioridad=PRIORIDAD, default=None):
    """
    Devuelve la coordenada [e,n,z] de la fuente de mayor prioridad
    presente en `fuentes` (un dict como los que arma buscar_datos_estacion).
    """
    for k in prioridad:
        if k in fuentes:
            return fuentes[k]
    return default

def _fuentes_desde_estado(nombre, estado):
    """
    Del estado dinámico ({nombre: PuntoEstado}) saca las fuentes
    disponibles para un punto. Devuelve un dict {origen: [e,n,z]}.
    """
    if not estado or nombre not in estado:
        return {}
    pe = estado[nombre]
    return {pe.origen: list(pe.coord)}

def buscar_datos_estacion(stationRecord: str, backBearing:str, fieldBook: Element, reductions: Element, estado=None, cache=None):
    """
    Extrae del libro completo los datos de la estación
    a partir del ID:

        Coordenadas de estación y orientación, offset del limbo y altura.

    `estado` (opcional) es el estado dinámico del reprocesamiento
    ({nombre: PuntoEstado}, ver computo.py). Si el punto de estación o de
    orientación está ahí, se agrega como fuente 'recalculado' o 'forzado'.
    Sin estado el comportamiento es el de siempre.

    `cache` (opcional, un dict que vive lo que dura un cálculo): guarda la
    parte que sale del XML, que es igual para todos los puntos de una
    misma estación/orientación. Lo del estado se superpone siempre.
    """
    clave = ('datos_estacion', stationRecord, backBearing)
    if cache is not None and clave in cache:
        base = cache[clave]
    else:
        base = _datos_estacion_xml(stationRecord, backBearing, fieldBook, reductions)
        if cache is not None:
            cache[clave] = base

    puntos, puntos_or, angol, altura, et_name, or_name = base

    # copias: el que llama puede guardar estas listas en registros
    puntos = {k: list(v) for k, v in puntos.items()}
    puntos_or = {k: list(v) for k, v in puntos_or.items()}

    puntos.update(_fuentes_desde_estado(et_name, estado))
    puntos_or.update(_fuentes_desde_estado(or_name, estado))

    return puntos,puntos_or,angol,altura

def _datos_estacion_xml(stationRecord, backBearing, fieldBook, reductions):
    """La parte de buscar_datos_estacion que sólo depende del XML."""

    estacion = fieldBook.find('.//StationRecord[@ID="{}"]'.format(stationRecord))
    if estacion is None: raise(ValueError("Estación no Encontrada"))

    orientacion = fieldBook.find('.//BackBearingRecord[@ID="{}"]'.format(backBearing))
    if orientacion is None: raise(ValueError("Estación no Encontrada"))

    maybe_et_name = estacion.find('.//StationName')
    et_name = None if maybe_et_name is None else maybe_et_name.text

    maybe_pt_et_r = reductions.xpath('.//Point[Name[text()="{}"]]'.format(et_name))

    maybe_pt_et_fb = fieldBook.xpath('.//PointRecord[Name[text()="{}"] and Grid]'.format(et_name))

    puntos = {}

    if len(maybe_pt_et_fb) == 1:
        pt_et = maybe_pt_et_fb[0]
        n = maybe_float(pt_et,'North')
        e = maybe_float(pt_et,'East')
        z = maybe_float(pt_et,'Elevation')
        puntos['ingresado'] = [e,n,z]

    if len(maybe_pt_et_r) == 1:
        pt_et = maybe_pt_et_r[0]
        n = maybe_float(pt_et,'North')
        e = maybe_float(pt_et,'East')
        z = maybe_float(pt_et,'Elevation')
        puntos['calculado'] = [e,n,z]

    maybe_or_name = orientacion.find('.//BackSight')
    or_name = None if maybe_or_name is None else maybe_or_name.text

    maybe_pt_or_r = reductions.xpath('.//Point[Name[text()="{}"]]'.format(or_name))

    maybe_pt_or_fb = fieldBook.xpath('.//PointRecord[Name[text()="{}"] and Grid]'.format(or_name))

    maybe_pt_or_fb_az = fieldBook.xpath('.//PointRecord[Name[text()="{}"] and Azimuth]'.format(or_name))

    puntos_or = {}

    if len(maybe_pt_or_fb) == 1:
        pt_or = maybe_pt_or_fb[0]
        n = maybe_float(pt_or,'North')
        e = maybe_float(pt_or,'East')
        z = maybe_float(pt_or,'Elevation')
        puntos_or['ingresado'] = [e,n,z]

    if len(maybe_pt_or_fb_az) == 1:
        pt_or = maybe_pt_or_fb_az[0]
        az = maybe_float(pt_or,'Azimuth')
        puntos_or['azimuth'] = [az]

    if len(maybe_pt_or_r) == 1:
        pt_or = maybe_pt_or_r[0]
        n = maybe_float(pt_or,'North')
        e = maybe_float(pt_or,'East')
        z = maybe_float(pt_or,'Elevation')
        puntos_or['calculado'] = [e,n,z]

    angol = maybe_float(orientacion,"Face1HorizontalCircle")

    altura = maybe_float(estacion,"TheodoliteHeight")

    return puntos,puntos_or,angol,altura,et_name,or_name

def registro_por_id(fieldBook, tag, id, cache=None):
    """
    fieldBook.xpath('.//{tag}[@ID="{id}"]') pero con un índice por ID
    guardado en `cache` (se arma una vez por cálculo).
    """
    if cache is None:
        return fieldBook.xpath('.//{}[@ID = "{}"]'.format(tag, id))
    indice = cache.get('indice_id')
    if indice is None:
        indice = {}
        for el in fieldBook.iter():
            i = el.get('ID') if isinstance(el.tag, str) else None
            if i is not None:
                indice.setdefault((el.tag, i), []).append(el)
        cache['indice_id'] = indice
    return indice.get((tag, id), [])

def calcular_asol(estacion,orientacion,angol,*_):
    """
    a partir de la salida de buscar_datos_estacion
    calcula el asol a aplicar.
    """

    ex : float = 0
    ey : float = 0
    ox : float = 0
    oy : float = 0

    # Misma prioridad que se usa para la coordenada de la estación
    # (antes acá se priorizaba 'calculado' y allá 'ingresado').
    c_est = coord_preferida(estacion)
    if c_est is not None:
        ex,ey,_ = c_est

    c_or = coord_preferida(orientacion)
    if c_or is not None:
        ox,oy,_ = c_or
    elif 'azimuth' in orientacion:
        az,*_ = orientacion['azimuth']
        return az - angol
    
    dx = ox - ex
    dy = oy - ey

    az_calc = np.degrees(np.atan2(dx,dy))

    return az_calc - angol

