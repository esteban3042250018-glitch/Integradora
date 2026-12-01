"""Reglas sencillas del flujo de estados de un oficio."""

ESTADOS_FLUJO = ('Creado', 'Aprobado', 'Enviado', 'Acusado')
ESTADOS_POSTERIORES_A_CREACION = ('Aprobado', 'Enviado', 'Acusado')


def oficio_ya_supero_creacion(estado_actual):
    """Indica si el oficio ya llegó a una etapa que impide editar su creación."""
    return estado_actual in ESTADOS_POSTERIORES_A_CREACION


def validar_transicion(estado_actual, estado_nuevo):
    """Permite avanzar únicamente al siguiente estado del flujo."""
    if estado_actual not in ESTADOS_FLUJO:
        raise ValueError(
            f'El estado actual {estado_actual!r} no pertenece al flujo autorizado.'
        )
    if estado_nuevo not in ESTADOS_FLUJO:
        raise ValueError(f'El estado {estado_nuevo!r} no forma parte del flujo.')

    indice_actual = ESTADOS_FLUJO.index(estado_actual)
    indice_nuevo = ESTADOS_FLUJO.index(estado_nuevo)
    if indice_nuevo == indice_actual + 1:
        return
    if indice_nuevo <= indice_actual:
        raise ValueError(
            'No se puede regresar a un estado anterior ni repetir uno ya completado.'
        )

    siguiente = ESTADOS_FLUJO[indice_actual + 1]
    raise ValueError(f'Primero debes completar el estado {siguiente}.')
