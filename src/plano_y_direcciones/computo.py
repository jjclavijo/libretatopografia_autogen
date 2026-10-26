from plano_y_direcciones import parse as pa
from plano_y_direcciones import topo as to
from math import radians
from itertools import chain

def calcular_registro(id,fb,re):

    pointRecord = fb.xpath('.//PointRecord[@ID = "{}"]'.format(id))[0]
    h,v,d,t,e,o = pa.lectura_a_hvdPkt(pointRecord)

    #TODO: Maybe
    metodo = pointRecord.xpath('.//Method')[0].text

    t = fb.xpath('.//TargetRecord[@ID = "{}"]'.format(t))[0]
    kp,hp,tp = pa.prisma_a_PkhTipo(t)
    e_data = pa.buscar_datos_estacion(e, o, fb, re)
    he = e_data[-1]
    azol = pa.calcular_asol(*e_data)
    be,bn,bz = e_data[0].get('recalculado',
                             e_data[0].get('ingresado',
                                           e_data[0].get('calculado',
                                                         [None,None,None])))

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

def generar_registro(id,fb,re):

    pointRecord = fb.xpath('.//PointRecord[@ID = "{}"]'.format(id))[0]
    h,v,d,t,e,o = pa.lectura_a_hvdPkt(pointRecord)
    stationRecords = fb.xpath('.//StationRecord[@ID = "{}"]'.format(e))

    metodo = pointRecord.xpath('.//Method')[0].text
    nombre = pointRecord.xpath('.//Name')[0].text
    codigo = pointRecord.xpath('.//Code')[0].text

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

    t = fb.xpath('.//TargetRecord[@ID = "{}"]'.format(t))[0]
    kp,hp,tp = pa.prisma_a_PkhTipo(t)
    e_data = pa.buscar_datos_estacion(e, o, fb, re)
    he = e_data[-1]
    azol = pa.calcular_asol(*e_data)
    be,bn,bz = e_data[0].get('recalculado',
                             e_data[0].get('ingresado',
                                           e_data[0].get('calculado',
                                                         [None,None,None])))

    if any([i is None for i in [be,bn,bz]]):
        #warning
        pass

    registro = {'id':id,
                'tipo':metodo,
                'estacion':estacion,
                'estacion_id':e,
                'orientacion_id':o,
                'nombre':nombre,
                'codigo':codigo
     }


    hpp = hp

    if metodo == "AngleOnly":
        d = 1
        hpp = 0
    
    if h is None:
        nor = pa.maybe_float(pointRecord,'North')
        est = pa.maybe_float(pointRecord,'East')
        zet = pa.maybe_float(pointRecord,'Elevation')
    
        registro['coordenada']=[est,nor,zet]
        ΔE,ΔN,ΔZ = [None]*3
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

def procesar_libreta(fb,re,filtro=None,transformer=None):
    """
    UNA PARTE de dibujo PASA A COMPUTO REFACTOREAR!
    """

    _get_id = lambda x: x.attrib['ID']
    station_ids = list(map(_get_id,fb.xpath('StationRecord[@ID]')))

    _rg_gen = lambda x: generar_registro(x,fb,re)

    estaciones = []

    for s in station_ids:
        pids = fb.xpath(f'PointRecord[StationID[text()="{s}"]]/@ID')

        if len(pids) == 0:
            continue

        datos = map(_rg_gen,pids)

        if filtro is not None:
            datos = filter(filtro,datos)

        pointRecord = fb.xpath('.//PointRecord[@ID = "{}"]'.format(pids[0]))[0]
        h,v,d,t,e,o = pa.lectura_a_hvdPkt(pointRecord)
        e_data = pa.buscar_datos_estacion(e, o, fb, re)

        nombre = fb.xpath(f'StationRecord[@ID="{s}"]/StationName/text()')[0]
        coordenadas = e_data[0].get('ingresado',e_data[0].get('calculado',None))

        registro = {'tipo':'DirectReading',
                    'prisma':'CustomPrism',
                    'codigo':'Estacion',
                    'nombre':nombre,
                    'coordenada':coordenadas
                   }

        datos = chain([registro],datos)

        if transformer is not None:
            datos = map(transformer,datos)

        estaciones.extend([*datos])

    return estaciones

