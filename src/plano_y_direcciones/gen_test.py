from plano_y_direcciones import dibujo
dwg = dibujo.iniciar_dibujo()
pr,las,dd = dibujo.se_nueva_estacion(dwg,"ET1")
blq = pr(10,10,10,'1','inicio')
blq = las(11,12,11,'2','final')
blq = pr(11,13,10,'1','inicio')
dd(10,10,10,11,11,11,'5','linea')
dwg.modelspace().add_blockref(blq.name,(0,0,0))
dwg.saveas('pruebita.dxf')

def dibujar(datos,nombre,dwg):

    pr,las,dd = dibujo.se_nueva_estacion(dwg,nombre)
    blq = None # MAL

    for i in datos:
        if i.get('tipo','Error') == 'DirectReading':
            if i.get('prisma','Error') == 'CustomPrism':
                blq = pr(*i['coordenada'],i['nombre'],i['codigo'])
            elif i.get('prisma','Error') == 'DRTarget':
                print(i)
                blq = las(*i['coordenada'],i['nombre'],i['codigo'])
        elif i.get('tipo','Error') == 'AngleOnly':
            if 'salida' in i:
                blq = dd(*i['salida'],*i['llegada'],i['nombre'],i['codigo'])

    return blq
