"""Autenticación local de empleados."""
import hashlib
import hmac
import os

import pg8000.dbapi as dbapi

from controller.database_connection import (
    Database_connection,
    database_cursor,
    database_transaction,
)

ITERATIONS = 600_000
SALT_LENGTH = 16
PASSWORD_MIN_LENGTH = 12
_DUMMY_SALT = b'gestion-local-auth'


def _password_hash(password, salt):
    return hashlib.pbkdf2_hmac(
        'sha256', password.encode('utf-8'), salt, ITERATIONS,
    )


def autenticar_usuario_local(nombre_usuario, password):
    """Autentica con el correo institucional del empleado y su contraseña."""
    usuario = str(nombre_usuario or '').strip().casefold()
    password = str(password or '')
    if not usuario or not password or len(password) > 1024:
        return None

    conexion = Database_connection().get_connection()
    try:
        with database_cursor(conexion) as cursor:
            cursor.execute(
                """
                SELECT e.id_empleado, e.correo, c.salt, c.password_hash
                FROM correspondencia.empleado e
                JOIN correspondencia.credenciales_locales c
                  ON c.id_empleado = e.id_empleado AND c.activo = TRUE
                WHERE LOWER(BTRIM(e.correo)) = %s
                  AND e.activo = TRUE
                  AND EXISTS (
                      SELECT 1
                      FROM correspondencia.area_empleado ae
                      JOIN correspondencia.areas a
                        ON a.id_area = ae.id_area AND a.activo = TRUE
                      WHERE ae.id_empleado = e.id_empleado
                        AND ae.activo = TRUE
                  )
                """,
                (usuario,),
            )
            registro = cursor.fetchone()
        if registro is None:
            _password_hash(password, _DUMMY_SALT)
            return None
        hash_calculado = _password_hash(password, bytes(registro[2]))
        if not hmac.compare_digest(hash_calculado, bytes(registro[3])):
            return None
        return {
            'id_empleado': int(registro[0]),
            'correo': str(registro[1]).strip().casefold(),
        }
    except dbapi.Error as error:
        raise RuntimeError(
            'No se pudo validar el acceso local. Comprueba que se haya '
            'instalado database/local_auth.sql y que PostgreSQL esté disponible.'
        ) from error
    finally:
        conexion.close()


def obtener_acceso_local_activo(id_empleado):
    conexion = Database_connection().get_connection()
    try:
        with database_cursor(conexion) as cursor:
            cursor.execute(
                """
                SELECT EXISTS (
                    SELECT 1
                    FROM correspondencia.credenciales_locales
                    WHERE id_empleado = %s AND activo = TRUE
                )
                """,
                (int(id_empleado),),
            )
            row = cursor.fetchone()
            return bool(row and row[0])
    except dbapi.Error as error:
        raise RuntimeError(
            'No se pudo consultar el acceso local. Comprueba que se haya '
            'instalado database/local_auth.sql.'
        ) from error
    finally:
        conexion.close()


def guardar_credencial_local(id_empleado, password):
    """Crea o restablece el acceso local de un empleado activo con área."""
    id_empleado = int(id_empleado)
    password = str(password or '')
    if len(password) < PASSWORD_MIN_LENGTH:
        raise ValueError(
            f'La contraseña debe tener al menos {PASSWORD_MIN_LENGTH} caracteres.'
        )
    if len(password) > 1024:
        raise ValueError('La contraseña excede el tamaño permitido.')

    salt = os.urandom(SALT_LENGTH)
    digest = _password_hash(password, salt)
    conexion = Database_connection().get_connection()
    try:
        with database_transaction(conexion):
            with database_cursor(conexion) as cursor:
                cursor.execute(
                    """
                    SELECT e.id_empleado
                    FROM correspondencia.empleado e
                    WHERE e.id_empleado = %s AND e.activo = TRUE
                      AND EXISTS (
                          SELECT 1
                          FROM correspondencia.area_empleado ae
                          JOIN correspondencia.areas a
                            ON a.id_area = ae.id_area AND a.activo = TRUE
                          WHERE ae.id_empleado = e.id_empleado
                            AND ae.activo = TRUE
                      )
                    FOR UPDATE
                    """,
                    (id_empleado,),
                )
                if cursor.fetchone() is None:
                    raise ValueError(
                        'El empleado debe estar activo y asignado a un área activa.'
                    )
                cursor.execute(
                    """
                    INSERT INTO correspondencia.credenciales_locales
                        (id_empleado, salt, password_hash, activo, actualizado_en)
                    VALUES (%s, %s, %s, TRUE, CURRENT_TIMESTAMP)
                    ON CONFLICT (id_empleado) DO UPDATE
                    SET salt = EXCLUDED.salt,
                        password_hash = EXCLUDED.password_hash,
                        activo = TRUE,
                        actualizado_en = CURRENT_TIMESTAMP
                    """,
                    (id_empleado, salt, digest),
                )
    except dbapi.Error as error:
        raise RuntimeError(
            'No se pudo guardar el acceso local. Comprueba que se haya '
            'instalado database/local_auth.sql y que PostgreSQL esté disponible.'
        ) from error
    finally:
        conexion.close()


def desactivar_acceso_local(id_empleado):
    conexion = Database_connection().get_connection()
    try:
        with database_transaction(conexion):
            with database_cursor(conexion) as cursor:
                cursor.execute(
                    """
                    UPDATE correspondencia.credenciales_locales
                    SET activo = FALSE, actualizado_en = CURRENT_TIMESTAMP
                    WHERE id_empleado = %s AND activo = TRUE
                    """,
                    (int(id_empleado),),
                )
                if cursor.rowcount == 0:
                    raise ValueError('El empleado no tiene un acceso local activo.')
    except dbapi.Error as error:
        raise RuntimeError(
            'No se pudo desactivar el acceso local. Comprueba que se haya '
            'instalado database/local_auth.sql y que PostgreSQL esté disponible.'
        ) from error
    finally:
        conexion.close()
