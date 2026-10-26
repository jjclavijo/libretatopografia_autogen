"""
Aplicar una transformación de coordenadas a los registros (de la libreta o
de un listado), como último paso antes de dibujar / exportar.

Una transformación es cualquier función f(e, n, z) -> (E, N, Z); z puede
ser None. Por ejemplo la que devuelve helmert.ajustar(...).funcion, o la
que se pega en un notebook desde el código que genera ese ajuste.

    from plano_y_direcciones.transformar import transformer
    dibujo.dibujar_fb_re(fb, re, 'x.dxf', transformer=transformer(helmert))
"""

CAMPOS_COORD = ('coordenada', 'salida', 'llegada')


def transformar_registro(f, registro):
    """Copia del registro con f aplicada a coordenada / salida / llegada."""
    nuevo = dict(registro)
    for campo in CAMPOS_COORD:
        c = registro.get(campo)
        if c is None or c[0] is None or c[1] is None:
            continue
        nuevo[campo] = list(f(*c))
    nuevo['transformado'] = True
    return nuevo


def transformer(f):
    """Arma el `transformer` (registro -> registro) que usan dibujo y computo."""
    if f is None:
        return None
    return lambda registro: transformar_registro(f, registro)


def componer(*fs):
    """componer(f, g)(e, n, z) == g(*f(e, n, z)). Ignora los None."""
    fs = [f for f in fs if f is not None]

    def compuesta(e, n, z=None):
        for f in fs:
            e, n, z = f(e, n, z)
        return e, n, z
    return compuesta


def traslacion(de=0.0, dn=0.0, dz=0.0):
    """Transformación simple, de ejemplo / para pruebas."""
    def f(e, n, z=None):
        return e + de, n + dn, (None if z is None else z + dz)
    return f
