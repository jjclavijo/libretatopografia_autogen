from plano_y_direcciones import parse as pa
from plano_y_direcciones import topo as to
from plano_y_direcciones import estado as es
from math import radians
from itertools import chain
import warnings

def calcular_registro(id,fb,re,estado=None):

    pointRecord = fb.xpath('.//PointRecord[@ID = "{}"]'.format(id))[0]
    h,v,d,t,e,o = pa.lectura_a_hvdPkt(pointRecord)

    #TODO: Maybe
    metodo = pointRecord.xpath('.//Method')[0].text

    t = fb.xpath('.//TargetRecord[@ID = "{}"]'.format(t))[0]
    kp,hp,tp = pa.prisma_a_PkhTipo(t)
    e_data = pa.buscar_datos_estacion(e, o, fb, re, estado)
    he = e_data[-1]
    azol = pa.calcular_asol(*e_data)
    be,bn,bz = pa.coord_preferida(e_data[0], default=[None,None,None])

    if any([i is None for i in [be,bn,bz]]):
        #warning
        pass

    hpp = hp

    if metodo == "AngleOnly":
        d = 1
        hpp = 0
    
    ΔE,ΔN,ΔZ = to.calcular_Obs(radians(h),radians(v),d,kp,radians(azol))

    if metodo == "AngleOnly":
        return ΔE,ΔN,ΔZ,tp,hp,metodo

    ΔZ = ΔZ - hpp + he

    return be+ΔE,bn+ΔN,bz+ΔZ,tp,hp,metodo

def generar_registro(id,fb,re,estado=None,cache=None):
    """
    Calcula un PointRecord. Si se pasa `estado`, las coordenadas de la
    estación y de la orientación se buscan también ahí (ver estado.py).
    No modifica el estado: eso lo hace quien llama, con
    estado.actualizar_estado(estado, registro).

    `cache`: dict opcional que dura un cálculo (índices y datos de
    estación). Sólo acelera; el resultado es el mismo.
    """

    pointRecord = pa.registro_por_id(fb, 'PointRecord', id, cache)[0]
    h,v,d,t,e,o = pa.lectura_a_hvdPkt(pointRecord)
    stationRecords = pa.registro_por_id(fb, 'StationRecord', e, cache)

    metodo = pointRecord.xpath('.//Method')[0].text
    nombre = pointRecord.xpath('.//Name')[0].text
    codigo = pointRecord.xpath('.//Code')[0].text
    clasificacion = pointRecord.findtext('.//Classification')

    if stationRecords:
        stationRecord = stationRecords[0]
    else:
        registro = {'id':id,
                    'tipo':metodo,
                    'nombre':nombre,
                    'codigo':codigo,
                    'coordenada':
                    [
        pa.maybe_float(pointRecord,'East'),
        pa.maybe_float(pointRecord,'North'),
        pa.maybe_float(pointRecord,'Elevation')
                        ]
         }
        return registro



    #TODO: Maybe
    estacion = stationRecord.xpath('.//StationName')[0].text

    t = pa.registro_por_id(fb, 'TargetRecord', t, cache)[0]
    kp,hp,tp = pa.prisma_a_PkhTipo(t)
    e_data = pa.buscar_datos_estacion(e, o, fb, re, estado, cache)
    he = e_data[-1]
    azol = pa.calcular_asol(*e_data)
    be,bn,bz = pa.coord_preferida(e_data[0], default=[None,None,None])

    registro = {'id':id,
                'tipo':metodo,
                'estacion':estacion,
                'estacion_id':e,
                'orientacion_id':o,
                'nombre':nombre,
                'codigo':codigo,
                'clasificacion':clasificacion
     }

    if any([i is None for i in [be,bn,bz]]):
        warnings.warn(f"Punto {nombre} ({id}): la estación {estacion} no tiene coordenadas, no se calcula")
        registro['error'] = 'estacion_sin_coordenadas'
        return registro


    hpp = hp

    if metodo == "AngleOnly":
        d = 1
        hpp = 0
    
    if h is None:
        nor = pa.maybe_float(pointRecord,'North')
        est = pa.maybe_float(pointRecord,'East')
        zet = pa.maybe_float(pointRecord,'Elevation')
    
        registro['coordenada']=[est,nor,zet]
        # Sin lecturas no hay nada que calcular (antes seguía y fallaba en los assert)
        return registro
    else:
        try:
            ΔE,ΔN,ΔZ = to.calcular_Obs(radians(h),radians(v),d,kp,radians(azol))
        except TypeError:
            print(id," Da error")
            return registro


    assert ΔE is not None 
    assert ΔN is not None
    assert ΔZ is not None 

    if metodo == "AngleOnly":
        registro['salida']=[be,bn,bz+he]
        registro['llegada']=[be+ΔE,bn+ΔN,bz+he+ΔZ]

    if metodo == "DirectReading":
        ΔZ = ΔZ - hpp + he
        registro['coordenada']=[be+ΔE,bn+ΔN,bz+ΔZ]
        registro['prisma']=tp
        registro['Hprisma']=hp

    return registro

POINT_TEMPLATE = """
		<Point>
			<ID></ID>
			<Name></Name>
			<Code></Code>
			<SurveyMethod></SurveyMethod>
			<Classification></Classification>
			<Grid>
				<North></North>
				<East></East>
				<Elevation></Elevation>
			</Grid>
		</Point>
        """


def generar_reduccion(registro):
    
    pass

def registro_de_estacion(s, primer_pid, fb, re, estado=None, cache=None):
    """
    El registro "Estacion" que se dibuja como un punto más en el bloque
    de cada estación.
    """
    pointRecord = pa.registro_por_id(fb, 'PointRecord', primer_pid, cache)[0]
    h,v,d,t,e,o = pa.lectura_a_hvdPkt(pointRecord)
    e_data = pa.buscar_datos_estacion(e, o, fb, re, estado, cache)

    # str(): xpath text() devuelve un "smart string" que referencia al árbol
    nombre = str(fb.xpath(f'StationRecord[@ID="{s}"]/StationName/text()')[0])
    coordenadas = pa.coord_preferida(e_data[0])

    return {'tipo':'DirectReading',
            'prisma':'CustomPrism',
            'codigo':'Estacion',
            'nombre':nombre,
            'coordenada':coordenadas
           }

def procesar_estacion(s, fb, re, estado, politica=es.POLITICA_DEFAULT, cache=None):
    """
    Un paso de la "state monad": procesa todos los PointRecord de la
    estación `s` y devuelve (registros, estado_nuevo).

    Los registros se materializan en una lista (no un map lazy) porque
    cada uno puede depender del estado que dejaron los anteriores.
    """
    pids = fb.xpath(f'PointRecord[StationID[text()="{s}"]]/@ID')
    registros = []
    for pid in pids:
        r = generar_registro(pid, fb, re, estado, cache)
        estado = es.actualizar_estado(estado, r, politica)
        registros.append(r)
    return registros, estado

def calcular_libreta(fb, re, estado_inicial=None, politica=es.POLITICA_DEFAULT):
    """
    Recalcula toda la libreta pasando el estado de estación en estación.

    estado_inicial: {nombre: (E, N, Z)} o un estado ya armado
                    ({nombre: PuntoEstado}). Lo que se pase acá reemplaza
                    cualquier otra coordenada de ese punto.

    Devuelve (estaciones, estado_final), con
        estaciones = [(station_id, registro_estacion, [registros...]), ...]
    """
    if estado_inicial and not all(isinstance(v, es.PuntoEstado) for v in estado_inicial.values()):
        estado = es.estado_desde_coords(estado_inicial)
    else:
        estado = dict(estado_inicial or {})

    _get_id = lambda x: x.attrib['ID']
    station_ids = list(map(_get_id,fb.xpath('StationRecord[@ID]')))

    estaciones = []

    # Índices y datos de estación sacados del XML: valen sólo para este
    # cálculo (si se modifica el XML, el próximo cálculo arma otro).
    cache = {}

    for s in station_ids:
        pids = fb.xpath(f'PointRecord[StationID[text()="{s}"]]/@ID')

        if len(pids) == 0:
            continue

        # El registro de la estación se arma con el estado ANTES de
        # procesar sus puntos (es la coordenada con la que se calcularon).
        reg_est = registro_de_estacion(s, pids[0], fb, re, estado, cache)
        registros, estado = procesar_estacion(s, fb, re, estado, politica, cache)

        estaciones.append((s, reg_est, registros))

    return estaciones, estado

def estaciones_y_orientaciones(fb):
    """
    [{'station_id', 'estacion', 'orientacion'}, ...] por cada par
    estación/orientación de la libreta (una estación puede tener varias).
    """
    out = []
    for bb in fb.xpath('BackBearingRecord'):
        sid = bb.findtext('StationRecordID')
        st = fb.xpath(f'StationRecord[@ID="{sid}"]')
        out.append({'station_id': sid,
                    'estacion': st[0].findtext('StationName') if st else bb.findtext('Station'),
                    'orientacion': bb.findtext('BackSight')})
    return out

def nombres_estaciones_y_orientaciones(fb):
    """Conjunto de nombres de puntos usados como estación u orientación."""
    s = set()
    for d in estaciones_y_orientaciones(fb):
        s.add(d['estacion'])
        if d['orientacion']:
            s.add(d['orientacion'])
    return s

def puntos_ingresados(fb):
    """{nombre: (E, N, Z)} de los PointRecord con Grid (cargados a mano)."""
    out = {}
    for p in fb.xpath('PointRecord[Grid]'):
        c = (pa.maybe_float(p, 'East'), pa.maybe_float(p, 'North'), pa.maybe_float(p, 'Elevation'))
        if c[0] is not None and c[1] is not None:
            out.setdefault(p.findtext('Name'), c)
    return out

def puntos_de_libreta(fb, re, estado_inicial=None, politica=es.POLITICA_DEFAULT):
    """
    Todos los puntos con coordenadas de la libreta recalculada, un valor
    por nombre, con la misma prioridad que se usa para las estaciones:
    forzado > ingresado > recalculado.

    Devuelve ({nombre: (E, N, Z)}, estado_final).
    """
    _, estado = calcular_libreta(fb, re, estado_inicial, politica)
    puntos = {n: p.coord for n, p in estado.items() if p.origen == es.RECALCULADO}
    puntos.update(puntos_ingresados(fb))
    puntos.update({n: p.coord for n, p in estado.items() if p.origen == es.FORZADO})
    return puntos, estado

def aplicar_salida(reg_est, registros, filtro=None, transformer=None):
    """
    Último paso: filtrar y transformar. Va después de calcular todo, para
    que un punto filtrado igual sirva como estación u orientación.
    El registro de la estación no se filtra (como antes), sí se transforma.
    """
    datos = registros if filtro is None else filter(filtro, registros)
    datos = chain([reg_est], datos)
    if transformer is not None:
        datos = map(transformer, datos)
    return datos

def procesar_libreta(fb,re,filtro=None,transformer=None,
                     estado_inicial=None,politica=es.POLITICA_DEFAULT):
    """
    Igual que antes: devuelve la lista plana de registros (con el registro
    de cada estación adelante). Ahora calcula con estado dinámico.
    """
    estaciones, _ = calcular_libreta(fb, re, estado_inicial, politica)

    salida = []
    for s, reg_est, registros in estaciones:
        salida.extend(aplicar_salida(reg_est, registros, filtro, transformer))

    return salida

