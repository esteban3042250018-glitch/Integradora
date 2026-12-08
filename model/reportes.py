"""Filtros para los reportes de correspondencia."""
from datetime import date, datetime


def _fecha_oficio(valor):
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    try:
        return date.fromisoformat(str(valor)[:10])
    except (TypeError, ValueError) as error:
        raise ValueError(f'El oficio tiene una fecha inválida: {valor!r}.') from error


def filtrar_registros(registros, inicio, fin, estado='Todos los estados', areas=()):
    """Filtra oficios por periodo, estado y nombres de área."""
    if fin < inicio:
        raise ValueError('La fecha de fin debe ser igual o posterior a la de inicio.')

    estado_buscado = str(estado or '').strip().casefold()
    areas_buscadas = {
        str(area).strip().casefold()
        for area in areas
        if str(area).strip()
    }
    resultado = []
    for registro in registros:
        fecha = _fecha_oficio(registro.get('fecha'))
        if not inicio <= fecha <= fin:
            continue

        estado_registro = str(registro.get('estado') or 'Sin estado').strip()
        if estado_buscado not in ('', 'todos', 'todos los estados'):
            if estado_registro.casefold() != estado_buscado:
                continue

        if areas_buscadas:
            areas_registro = {
                area.strip().casefold()
                for area in str(registro.get('area') or '').split(',')
                if area.strip()
            }
            if not areas_buscadas.intersection(areas_registro):
                continue
        resultado.append(registro)

    return resultado
