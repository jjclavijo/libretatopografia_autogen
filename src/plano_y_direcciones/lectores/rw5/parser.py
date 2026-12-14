from copy import deepcopy

from lxml import etree

from .parse import (
    sp,
    oc,
    ls,
    bk,
    bd,
    ss,
    p_c,
)

from .convert import (
    write_target,
    write_station,
    write_point,
    write_keyed_point,
)

TARGET_DEFAULT = {
    'tipo': 'TargetRecord',
    'prism_type': 'CustomPrism',
    'prism_constant': -0.030,
    'target_height': 0.0,
}


def next_id(contador):
    valor = f"{contador:08x}"
    return valor, contador + 1


def nuevo_target(contexto, root, cual, cambios, contador):
    otro = 'target_fore' if cual == 'target_back' else 'target_back'

    if contexto[cual] is not None:
        base = contexto[cual]['data']
    elif contexto[otro] is not None:
        base = contexto[otro]['data']
    else:
        base = TARGET_DEFAULT

    data = deepcopy(base)
    data.update(cambios)

    target_id, contador = next_id(contador)

    target = write_target(data)
    target.set('ID', target_id)

    root.append(target)

    contexto[cual] = {
        'id': target_id,
        'data': data,
    }

    return contador


def parse_rw5(lineas, contador_inicial=1, oc_como_ingresado=True):
    """
    Traduce las líneas de un RW5 a registros JobXML (dentro de <Records>).

    contador_inicial: primer ID a usar (para no chocar con los registros
                      de cabecera de la plantilla JXL).
    oc_como_ingresado: si una estación (OC) es un punto que no apareció
                      antes (ni SP ni medido con distancia), sus
                      coordenadas del OC se escriben como punto KeyedIn.
                      Si ya apareció, NO se escriben: las calcula el
                      reprocesamiento (estado dinámico).
    """
    root = etree.Element('Records')

    contador = contador_inicial

    # Nombres de puntos que ya tienen coordenada (SP o medidos con distancia)
    conocidos = set()

    contexto = {
        'station': None,
        'back': None,
        'target_back': None,
        'target_fore': None,
    }

    for linea in lineas:
        linea = linea.strip()

        if not linea:
            continue

        # Comentarios normales
        if linea.startswith('--'):
            if linea.startswith('--P.C.'):
                data = p_c(linea)

                cual = (
                    'target_back'
                    if data['applies_to'] == 'backsight'
                    else 'target_fore'
                )

                contador = nuevo_target(
                    contexto,
                    root,
                    cual,
                    {
                        'prism_type': data['prism_type'],
                        'prism_constant': data['prism_constant'],
                    },
                    contador,
                )

            continue

        partes = linea.split(',')
        tipo = partes[0]

        # Registros que por ahora no interesan
        if tipo in ('JB', 'MO'):
            continue

        if tipo == 'SP':
            data = sp(*partes)

            point = write_keyed_point(
                data
            )

            point_id, contador = next_id(contador)
            point.set('ID', point_id)

            root.append(point)
            conocidos.add(data['name'])

            continue

        if tipo == 'OC':
            data = oc(*partes)

            if oc_como_ingresado and data['station_name'] not in conocidos:
                point = write_keyed_point({
                    'name': data['station_name'],
                    'code': data['code'],
                    'grid': {'north': data['north'],
                             'east': data['east'],
                             'elevation': data['elevation']},
                })
                point_id, contador = next_id(contador)
                point.set('ID', point_id)
                root.append(point)
                conocidos.add(data['station_name'])

            station_id, contador = next_id(contador)

            contexto['station'] = {
                'id': station_id,
                'data': data,
            }

            contexto['back'] = None

            continue

        if tipo == 'LS':
            data = ls(*partes)

            if contexto['station'] is not None:
                station_data = contexto['station']['data']

                if (
                    'theodolite_height' not in station_data
                    or station_data['theodolite_height']
                    != data['theodolite_height']
                ):
                    station_data['theodolite_height'] = (
                        data['theodolite_height']
                    )

            contador = nuevo_target(
                contexto,
                root,
                'target_fore',
                {
                    'target_height': data['target_height'],
                },
                contador,
            )

            # Un LS entre el OC y el BK es la altura del reflector de la
            # orientación (antes sólo se aplicaba al foresight y las visuales
            # BD quedaban con altura 0).
            if contexto['station'] is not None and contexto['back'] is None:
                contador = nuevo_target(
                    contexto,
                    root,
                    'target_back',
                    {
                        'target_height': data['target_height'],
                    },
                    contador,
                )

            continue

        if tipo == 'BK':
            data = bk(*partes)

            back_id, contador = next_id(contador)

            contexto['back'] = {
                'id': back_id,
                'data': data,
            }

            if contexto['station'] is None:
                raise ValueError("BK sin estación (falta el OC)")

            # Si no hubo un --P.C. para el backsight, se usa el target de
            # foresight o el default (antes fallaba con TypeError).
            if contexto['target_back'] is None:
                contador = nuevo_target(contexto, root, 'target_back', {}, contador)

            station_id = contexto['station']['id']
            back_id = contexto['back']['id']
            target_id = contexto['target_back']['id']

            station_root = write_station({
                'station': contexto['station'],
                'back': contexto['back'],
                'target_back': contexto['target_back'],
            })

            for record in station_root:
                if record.tag == 'StationRecord':
                    record.set('ID', station_id)

                elif record.tag == 'BackBearingRecord':
                    record.set('ID', back_id)
                    record.find('StationRecordID').text = station_id

                elif record.tag == 'TargetRecord':
                    record.set('ID', target_id)

            # El TargetRecord ya fue escrito cuando se creó/modificó
            # el target. No lo agregamos nuevamente.
            for record in station_root:
                if record.tag != 'TargetRecord':
                    root.append(record)

            continue

        if tipo == 'BD':
            data = bd(*partes)

            if contexto['station'] is None:
                raise ValueError("BD sin estación")

            if contexto['back'] is None:
                raise ValueError("BD sin backsight")

            if contexto['target_back'] is None:
                raise ValueError("BD sin target de backsight")

            station_id = contexto['station']['id']
            back_id = contexto['back']['id']
            target_id = contexto['target_back']['id']

            point = write_point(
                data,
                station_id,
                back_id,
                target_id,
            )

            point_id, contador = next_id(contador)
            point.set('ID', point_id)

            root.append(point)

            continue

        if tipo == 'SS':
            data = ss(*partes)

            if contexto['station'] is None:
                raise ValueError("SS sin estación")

            if contexto['back'] is None:
                raise ValueError("SS sin backsight")

            if contexto['target_fore'] is None:
                raise ValueError("SS sin target de foresight")

            point = write_point(
                data,
                contexto['station']['id'],
                contexto['back']['id'],
                contexto['target_fore']['id'],
            )

            point_id, contador = next_id(contador)
            point.set('ID', point_id)

            root.append(point)

            if data['edm_distance'] is not None:
                conocidos.add(data['name'])

            continue

        raise ValueError(
            f"Tipo de registro no soportado: {tipo}"
        )

    return root
