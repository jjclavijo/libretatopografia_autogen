def float_angle(f):
    grados,minuseg = f.split('.')
    
    min = minuseg[:2]
    seg = minuseg[2:]

    return float(grados) + float(min)/60. + float(seg)/3600.

def sp(tipo,pn,n,e,el,com,*basura):
    if tipo != 'SP': raise ValueError("Tipo de registro incorrecto")
    if pn[:2] != 'PN': raise ValueError("Numero de punto mal formateado")
    if n[:2] != 'N ': raise ValueError("Norte formateado")
    if e[:2] != 'E ': raise ValueError("Este mal formateado")
    if el[:2] != 'EL': raise ValueError("Elevacion mal formateado")
    if com[:2] != '--': raise ValueError("comentario mal formateado")

    data =  {
            'tipo': "PointRecord",
            'method': "Coordinates",
            'survey_method': "KeyedIn",
            'classification': "Normal",
            'name': pn[2:],
            'grid': { 'north': float(n[2:]),
                      'east': float(e[2:]),
                      'elevation': float(el[2:])
                     },
            'code': com[2:]
            }

    return data

def oc(tipo, op, n, e, el, com):
    if tipo != 'OC': raise ValueError("Tipo de registro incorrecto")
    if op[:2] != 'OP': raise ValueError("Operador mal formateado")
    if n[:2] != 'N ': raise ValueError("Norte mal formateado")
    if e[:2] != 'E ': raise ValueError("Este mal formateado")
    if el[:2] != 'EL': raise ValueError("Elevacion mal formateado")
    if com[:2] != '--': raise ValueError("Comentario mal formateado")

    data = {
            'station_name': op[2:],
            'north': float(n[2:]),
            'east': float(e[2:]),
            'elevation': float(el[2:]),
            'code': com[2:]
    }

    return data


def ls(tipo, hi, hr):
    if tipo != 'LS': raise ValueError("Tipo de registro incorrecto")
    if hi[:2] != 'HI': raise ValueError("Altura de instrumento mal formateada")
    if hr[:2] != 'HR': raise ValueError("Altura de reflector mal formateada")

    data = {
        'theodolite_height': float(hi[2:]),
        'target_height': float(hr[2:])
    }

    return data


def bk(tipo, op, bp, bs, bc):
    if tipo != 'BK': raise ValueError("Tipo de registro incorrecto")
    if op[:2] != 'OP': raise ValueError("Operador mal formateado")
    if bp[:2] != 'BP': raise ValueError("Punto de backsight mal formateado")
    if bs[:2] != 'BS': raise ValueError("Backsight mal formateado")
    if bc[:2] != 'BC': raise ValueError("Back circle mal formateado")

    data = {
        'station': op[2:],
        'backsight': bp[2:],
        'horizontal_circle': float_angle(bs[2:]),
        'horizontal_circle_corrected': float_angle(bc[2:])
    }

    return data


def bd(tipo, op, fp, ar, ze, sd, com):
    if tipo != 'BD': raise ValueError("Tipo de registro incorrecto")
    if op[:2] != 'OP': raise ValueError("Operador mal formateado")
    if fp[:2] != 'FP': raise ValueError("Punto observado mal formateado")
    if ar[:2] != 'AR': raise ValueError("Azimut mal formateado")
    if ze[:2] != 'ZE': raise ValueError("Cenital mal formateado")
    if sd[:2] != 'SD': raise ValueError("Distancia mal formateada")
    if com[:2] != '--': raise ValueError("Comentario mal formateado")

    distancia = float(sd[2:]) if sd[2:] else None

    data = {
        'station': op[2:],
        'name': fp[2:],
        'method': 'DirectReading' if distancia is not None else 'AngleOnly',
        'classification': 'BackSight',
        'horizontal_circle': float_angle(ar[2:]),
        'vertical_circle': float_angle(ze[2:]),
        'edm_distance': float(sd[2:]) if sd[2:] else None,
        'face': 'Face1',
        'code': com[2:]
    }

    return data

def ss(tipo, op, fp, ar, ze, sd, com):
    if tipo != 'SS':
        raise ValueError("Tipo de registro incorrecto")
    if op[:2] != 'OP':
        raise ValueError("Operador mal formateado")
    if fp[:2] != 'FP':
        raise ValueError("Punto observado mal formateado")
    if ar[:2] != 'AR':
        raise ValueError("Angulo horizontal mal formateado")
    if ze[:2] != 'ZE':
        raise ValueError("Angulo vertical mal formateado")
    if sd[:2] != 'SD':
        raise ValueError("Distancia mal formateada")
    if com[:2] != '--':
        raise ValueError("Comentario mal formateado")

    distancia = float(sd[2:]) if sd[2:] else None

    return {
        'tipo': 'PointRecord',
        'name': fp[2:],
        'code': com[2:],
        'method': 'DirectReading' if distancia is not None else 'AngleOnly',
        'survey_method': 'Fix',
        'classification': 'Normal',
        'horizontal_circle': float_angle(ar[2:]),
        'vertical_circle': float_angle(ze[2:]),
        'edm_distance': distancia,
        'face': 'Face1',
        'station': op[2:],
    }

def p_c(texto):
    prefijo = '--P.C. mm Applied:'
    if not texto.startswith(prefijo):
        raise ValueError("Registro P.C. mal formateado")

    valor, aplicacion = texto[len(prefijo):].strip().split(' ', 1)
    aplicacion = aplicacion.strip('()').split(':')
    
    modo = aplicacion[0]
    destino = aplicacion[1]

    return {
        'tipo': 'TargetRecord',
        'prism_constant': float(valor) / 1000,
        'prism_type': 'DRTarget' if modo == 'Reflectorless' else 'CustomPrism',
        'target_height': 0.0,
        'applies_to': destino,
    }
