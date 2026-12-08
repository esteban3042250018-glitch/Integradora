"""Consultas y operaciones del catálogo de áreas y empleados con borrado lógico."""

import pg8000.dbapi as dbapi

from controller.database_connection import (
    Database_connection,
    database_cursor,
    database_transaction,
)
from controller.config import config


def usuario_puede_consultar_global(correo):
    """Compara la cuenta con el único correo configurado para consulta global."""
    correo = str(correo or '').strip().casefold()
    correo_autorizado = str(
        config('GI_CONSULTA_GLOBAL_EMAIL', default='') or ''
    ).strip().casefold()
    return bool(correo and correo_autorizado and correo == correo_autorizado)

def usuario_puede_administrar(correo):
    """Comprueba el permiso administrativo configurado en el área activa."""
    correo = str(correo or '').strip().casefold()
    if not correo:
        return False
    conexion = Database_connection().get_connection()
    try:
        with database_cursor(conexion) as cursor:
            cursor.execute(
                """
                SELECT EXISTS (
                    SELECT 1
                    FROM correspondencia.empleado e
                    JOIN correspondencia.area_empleado ae
                      ON ae.id_empleado = e.id_empleado AND ae.activo = TRUE
                    JOIN correspondencia.areas a
                      ON a.id_area = ae.id_area AND a.activo = TRUE
                    WHERE LOWER(BTRIM(e.correo)) = %s
                      AND e.activo = TRUE
                      AND a.puede_administrar = TRUE
                )
                """,
                (correo,),
            )
            row = cursor.fetchone()
            return bool(row and row[0])
    except dbapi.Error as error:
        raise RuntimeError(
            f'No se pudo validar el permiso de administración: {error}'
        ) from error
    finally:
        conexion.close()


def listar_areas():
    """Devuelve únicamente áreas activas para nuevas asignaciones."""
    conexion = Database_connection().get_connection()
    try:
        with database_cursor(conexion) as cursor:
            cursor.execute(
                """SELECT id_area, nombre
                   FROM correspondencia.areas
                   WHERE activo = TRUE
                   ORDER BY nombre"""
            )
            return cursor.fetchall()
    except dbapi.Error as error:
        raise RuntimeError(f'No se pudieron consultar las áreas: {error}') from error
    finally:
        conexion.close()


def listar_areas_usuario(correo):
    """Devuelve las áreas activas asignadas al empleado autenticado."""
    correo = str(correo or '').strip().casefold()
    if not correo:
        raise ValueError('No se identificó el correo del usuario autenticado.')
    conexion = Database_connection().get_connection()
    try:
        with database_cursor(conexion) as cursor:
            cursor.execute(
                """
                SELECT DISTINCT a.id_area, a.nombre
                FROM correspondencia.areas a
                JOIN correspondencia.area_empleado ae
                  ON ae.id_area = a.id_area AND ae.activo = TRUE
                JOIN correspondencia.empleado e
                  ON e.id_empleado = ae.id_empleado AND e.activo = TRUE
                WHERE a.activo = TRUE
                  AND LOWER(BTRIM(e.correo)) = %s
                ORDER BY a.nombre
                """,
                (correo,),
            )
            return cursor.fetchall()
    except dbapi.Error as error:
        raise RuntimeError(
            f'No se pudieron consultar las áreas del usuario: {error}'
        ) from error
    finally:
        conexion.close()


def agregar_area(nombre, puede_administrar=False):
    """Crea un área o reactiva la existente si previamente fue desactivada."""
    nombre = str(nombre or '').strip()
    if not nombre:
        raise ValueError('El nombre del área es obligatorio.')
    conexion = Database_connection().get_connection()
    try:
        with database_transaction(conexion):
            with database_cursor(conexion) as cursor:
                cursor.execute(
                    """INSERT INTO correspondencia.areas
                           (nombre, activo, puede_administrar)
                       VALUES (%s, TRUE, %s)
                       ON CONFLICT (nombre) DO UPDATE
                           SET activo = TRUE,
                               puede_administrar = EXCLUDED.puede_administrar
                       RETURNING id_area""",
                    (nombre, bool(puede_administrar)),
                )
                row = cursor.fetchone()
                if row is None:
                    raise RuntimeError('PostgreSQL no devolvió el área guardada.')
                return row[0]
    except dbapi.Error as error:
        raise RuntimeError(f'No se pudo guardar el área: {error}') from error
    finally:
        conexion.close()


def listar_areas_administracion():
    """Lista las áreas activas junto con su permiso de administración."""
    conexion = Database_connection().get_connection()
    try:
        with database_cursor(conexion) as cursor:
            cursor.execute(
                """SELECT id_area, nombre, puede_administrar
                   FROM correspondencia.areas
                   WHERE activo = TRUE
                   ORDER BY nombre"""
            )
            return cursor.fetchall()
    except dbapi.Error as error:
        raise RuntimeError(
            f'No se pudieron consultar los permisos de las áreas: {error}'
        ) from error
    finally:
        conexion.close()


def establecer_permiso_administracion_area(id_area, puede_administrar):
    """Actualiza el permiso administrativo de un área activa."""
    conexion = Database_connection().get_connection()
    try:
        with database_transaction(conexion):
            with database_cursor(conexion) as cursor:
                cursor.execute(
                    """UPDATE correspondencia.areas
                       SET puede_administrar = %s
                       WHERE id_area = %s AND activo = TRUE""",
                    (bool(puede_administrar), int(id_area)),
                )
                if cursor.rowcount == 0:
                    raise ValueError(
                        'El área seleccionada no existe o ya está inactiva.')
    except dbapi.Error as error:
        raise RuntimeError(
            f'No se pudo actualizar el permiso de administración: {error}'
        ) from error
    finally:
        conexion.close()


def eliminar_area(id_area):
    """Desactiva el área y sus asignaciones; conserva todas las filas históricas."""
    conexion = Database_connection().get_connection()
    try:
        with database_transaction(conexion):
            with database_cursor(conexion) as cursor:
                cursor.execute(
                    """UPDATE correspondencia.areas
                       SET activo = FALSE
                       WHERE id_area = %s AND activo = TRUE""",
                    (int(id_area),),
                )
                if cursor.rowcount == 0:
                    raise ValueError('El área seleccionada no existe o ya está inactiva.')
                cursor.execute(
                    """UPDATE correspondencia.area_empleado
                       SET activo = FALSE
                       WHERE id_area = %s AND activo = TRUE""",
                    (int(id_area),),
                )
    except dbapi.Error as error:
        raise RuntimeError(f'No se pudo desactivar el área: {error}') from error
    finally:
        conexion.close()


def listar_empleados():
    """Lista empleados activos y únicamente sus asignaciones/áreas activas."""
    conexion = Database_connection().get_connection()
    try:
        with database_cursor(conexion) as cursor:
            cursor.execute(
                """SELECT e.id_empleado, e.correo,
                          COALESCE(
                              STRING_AGG(a.nombre, ', ' ORDER BY a.nombre)
                                  FILTER (WHERE a.id_area IS NOT NULL),
                              'Sin área'
                          ) AS areas
                   FROM correspondencia.empleado e
                   LEFT JOIN correspondencia.area_empleado ae
                     ON ae.id_empleado = e.id_empleado AND ae.activo = TRUE
                   LEFT JOIN correspondencia.areas a
                     ON a.id_area = ae.id_area AND a.activo = TRUE
                   WHERE e.activo = TRUE
                   GROUP BY e.id_empleado, e.correo
                   ORDER BY e.correo"""
            )
            return cursor.fetchall()
    except dbapi.Error as error:
        raise RuntimeError(f'No se pudieron consultar los usuarios: {error}') from error
    finally:
        conexion.close()


def agregar_empleado(correo, id_area):
    """Crea un empleado o reactiva uno inactivo y reactiva/crea su asignación."""
    correo = str(correo or '').strip().casefold()
    if not correo:
        raise ValueError('El correo es obligatorio.')
    if '@' not in correo:
        raise ValueError('Ingresa un correo electrónico válido.')
    conexion = Database_connection().get_connection()
    try:
        with database_transaction(conexion):
            with database_cursor(conexion) as cursor:
                cursor.execute(
                    """SELECT id_area FROM correspondencia.areas
                       WHERE id_area = %s AND activo = TRUE""",
                    (int(id_area),),
                )
                if cursor.fetchone() is None:
                    raise ValueError('El área seleccionada no existe o está inactiva.')

                cursor.execute(
                    """INSERT INTO correspondencia.empleado (correo, activo)
                       VALUES (%s, TRUE)
                       ON CONFLICT ((LOWER(BTRIM(correo)))) DO UPDATE
                           SET activo = TRUE
                       RETURNING id_empleado""",
                    (correo,),
                )
                id_empleado = cursor.fetchone()[0]
                cursor.execute(
                    """INSERT INTO correspondencia.area_empleado
                           (id_empleado, id_area, activo)
                       VALUES (%s, %s, TRUE)
                       ON CONFLICT (id_empleado, id_area) DO UPDATE
                           SET activo = TRUE""",
                    (id_empleado, int(id_area)),
                )
                return id_empleado
    except dbapi.IntegrityError as error:
        raise ValueError('No fue posible registrar el usuario o su asignación.') from error
    except dbapi.Error as error:
        raise RuntimeError(f'No se pudo registrar el usuario: {error}') from error
    finally:
        conexion.close()


def eliminar_empleado(id_empleado):
    """Desactiva al empleado y sus asignaciones sin borrar datos."""
    conexion = Database_connection().get_connection()
    try:
        with database_transaction(conexion):
            with database_cursor(conexion) as cursor:
                cursor.execute(
                    """UPDATE correspondencia.empleado
                       SET activo = FALSE
                       WHERE id_empleado = %s AND activo = TRUE""",
                    (int(id_empleado),),
                )
                if cursor.rowcount == 0:
                    raise ValueError('El usuario seleccionado no existe o ya está inactivo.')
                cursor.execute(
                    """UPDATE correspondencia.area_empleado
                       SET activo = FALSE
                       WHERE id_empleado = %s AND activo = TRUE""",
                    (int(id_empleado),),
                )
    except dbapi.Error as error:
        raise RuntimeError(f'No se pudo desactivar el usuario: {error}') from error
    finally:
        conexion.close()
