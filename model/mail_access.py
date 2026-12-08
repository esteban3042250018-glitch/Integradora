"""Permisos de acceso al panel Gmail, aislados de la administración."""
import unicodedata

import pg8000.dbapi as dbapi

from controller.database_connection import Database_connection, database_cursor


_AREAS_CON_CORRESPONDENCIA = {
    'direccion',
    'informatica',
    'departamento de servicios administrativos y tecnicos',
}


def usuario_puede_ver_correspondencia(correo):
    correo = str(correo or '').strip().casefold()
    if not correo:
        return False

    conexion = Database_connection().get_connection()
    try:
        with database_cursor(conexion) as cursor:
            cursor.execute(
                """
                SELECT DISTINCT a.nombre
                FROM correspondencia.empleado e
                JOIN correspondencia.area_empleado ae
                  ON ae.id_empleado = e.id_empleado AND ae.activo = TRUE
                JOIN correspondencia.areas a
                  ON a.id_area = ae.id_area AND a.activo = TRUE
                WHERE LOWER(BTRIM(e.correo)) = %s
                  AND e.activo = TRUE
                """,
                (correo,),
            )
            areas = cursor.fetchall()
    except dbapi.Error as error:
        raise RuntimeError(
            f'No se pudo validar el acceso a Correspondencia: {error}'
        ) from error
    finally:
        conexion.close()

    for (nombre,) in areas:
        normalizado = ''.join(
            character
            for character in unicodedata.normalize('NFKD', str(nombre or ''))
            if not unicodedata.combining(character)
        ).casefold().strip()
        if normalizado in _AREAS_CON_CORRESPONDENCIA:
            return True
    return False
