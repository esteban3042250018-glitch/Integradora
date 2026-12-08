"""Consultas, historial, archivos y transiciones de estado de los oficios."""
from pathlib import Path, PurePosixPath
import shutil

import pg8000.dbapi as dbapi

from controller.database_connection import (
    Database_connection,
    database_cursor,
    database_transaction,
)
from controller.sftp_storage import (
    revertir_transferencia_oficio,
    transferir_oficio_a_estado,
)
from model.document_store import mover_carpeta_oficio
from model.areas_usuarios import usuario_puede_consultar_global
from model.flujo_estados import (
    ESTADOS_FLUJO, oficio_ya_supero_creacion,
    validar_transicion as _validar_transicion,
)
ESTADOS_COMUNES = (
    'Registrado', 'Creado', 'Enviado', 'Aprobado', 'Acusado', 'Sin estado',
)


def _db():
    return Database_connection()


def _filas(cursor):
    columnas = [columna[0] for columna in cursor.description]
    return [dict(zip(columnas, fila)) for fila in cursor.fetchall()]


def listar_oficios_dashboard(correo=None):
    """Devuelve todos los oficios activos y agrupa sus áreas emisoras."""
    if not usuario_puede_consultar_global(correo):
        raise PermissionError(
            'Solo la cuenta configurada puede consultar documentos de todas las áreas.'
        )
    conexion = _db().get_connection()
    try:
        with database_cursor(conexion) as cursor:
            cursor.execute("""
                SELECT o.id_oficio, o.folio, o.asunto, o.fecha, o.ruta,
                       COALESCE(areas.nombre, 'Área no identificada') AS area,
                       COALESCE(e.estatus_oficio::text, 'Sin estado') AS estado,
                       COALESCE(oe.fecha_modificacion, o.fecha::timestamp) AS fecha_estado
                FROM correspondencia.oficios_envio o
                LEFT JOIN (
                    SELECT oa.id_oficio,
                           STRING_AGG(DISTINCT a.nombre, ', ' ORDER BY a.nombre) AS nombre
                    FROM correspondencia.oficios_area_emision oa
                    JOIN correspondencia.areas a ON a.id_area = oa.id_area
                    GROUP BY oa.id_oficio
                ) areas ON areas.id_oficio = o.id_oficio
                LEFT JOIN LATERAL (
                    SELECT historial.id_estatus, historial.fecha_modificacion
                    FROM correspondencia.oficios_estatus historial
                    WHERE historial.id_oficio = o.id_oficio
                      AND historial.activo = TRUE
                    ORDER BY historial.fecha_modificacion DESC,
                             historial.id_oficio_estatus DESC
                    LIMIT 1
                ) oe ON TRUE
                LEFT JOIN correspondencia.estatus_oficios e
                  ON e.id_estatus = oe.id_estatus
                WHERE COALESCE(LOWER(o.estatus_actividad), 'activo') = 'activo'
                ORDER BY o.fecha DESC, o.id_oficio DESC
            """)
            return _filas(cursor)
    except dbapi.Error as error:
        raise RuntimeError(
            f'No se pudo consultar el Dashboard institucional: {error}'
        ) from error
    finally:
        conexion.close()


def listar_oficios_area(correo):
    """Devuelve oficios asociados a las áreas activas del usuario."""
    correo = str(correo or '').strip().casefold()
    if not correo:
        raise ValueError('No se identificó el correo del usuario autenticado.')

    conexion = _db().get_connection()
    try:
        with database_cursor(conexion) as cursor:
            cursor.execute("""
                SELECT DISTINCT o.id_oficio, o.folio, o.asunto, o.fecha, o.ruta,
                       a.nombre AS area,
                       COALESCE(e.estatus_oficio::text, 'Sin estado') AS estado,
                       COALESCE(oe.fecha_modificacion, o.fecha::timestamp) AS fecha_estado
                FROM correspondencia.oficios_envio o
                JOIN correspondencia.oficios_area_emision oa
                  ON oa.id_oficio = o.id_oficio
                JOIN correspondencia.areas a
                  ON a.id_area = oa.id_area AND a.activo = TRUE
                JOIN correspondencia.area_empleado ae
                  ON ae.id_area = a.id_area AND ae.activo = TRUE
                JOIN correspondencia.empleado em
                  ON em.id_empleado = ae.id_empleado AND em.activo = TRUE
                LEFT JOIN LATERAL (
                    SELECT historial.id_estatus, historial.fecha_modificacion
                    FROM correspondencia.oficios_estatus historial
                    WHERE historial.id_oficio = o.id_oficio
                      AND historial.activo = TRUE
                    ORDER BY historial.fecha_modificacion DESC,
                             historial.id_oficio_estatus DESC
                    LIMIT 1
                ) oe ON TRUE
                LEFT JOIN correspondencia.estatus_oficios e
                  ON e.id_estatus = oe.id_estatus
                WHERE LOWER(BTRIM(em.correo)) = %s
                  AND COALESCE(LOWER(o.estatus_actividad), 'activo') = 'activo'
                ORDER BY o.fecha DESC, o.id_oficio DESC
            """, (correo,))
            return _filas(cursor)
    except dbapi.Error as error:
        raise RuntimeError(
            f'No se pudieron consultar los oficios de tu área: {error}'
        ) from error
    finally:
        conexion.close()


def _validar_acceso_area(cursor, id_oficio, correo):
    correo = str(correo or '').strip()
    if not correo:
        raise ValueError('No se identificó el correo del usuario autenticado.')
    cursor.execute("""
        SELECT EXISTS (
            SELECT 1
            FROM correspondencia.oficios_area_emision oa
            JOIN correspondencia.area_empleado ae
              ON ae.id_area = oa.id_area AND ae.activo = TRUE
            JOIN correspondencia.empleado em
              ON em.id_empleado = ae.id_empleado AND em.activo = TRUE
            JOIN correspondencia.areas a
              ON a.id_area = ae.id_area AND a.activo = TRUE
            WHERE oa.id_oficio = %s
              AND LOWER(BTRIM(em.correo)) = LOWER(BTRIM(%s))
        )
    """, (int(id_oficio), correo))
    if not cursor.fetchone()[0]:
        raise PermissionError(
            'No puedes modificar un oficio que no pertenece a tu área.'
        )


def obtener_archivos_oficio(id_oficio, correo=None, validar_area=False):
    """Devuelve el oficio original y todos sus documentos adjuntos."""
    conexion = _db().get_connection()
    try:
        with database_cursor(conexion) as cursor:
            if validar_area:
                _validar_acceso_area(cursor, id_oficio, correo)

            cursor.execute(
                "SELECT folio, ruta FROM correspondencia.oficios_envio "
                "WHERE id_oficio = %s",
                (int(id_oficio),),
            )
            oficio = cursor.fetchone()
            if not oficio:
                raise ValueError('No se encontró el oficio solicitado.')

            cursor.execute("""
                SELECT id_aprobado, ruta, fecha_ingreso
                FROM correspondencia.aprobados
                WHERE id_oficio = %s
                ORDER BY fecha_ingreso DESC, id_aprobado DESC
            """, (int(id_oficio),))
            aprobados = _filas(cursor)

            cursor.execute("""
                SELECT id_acuse, ruta, fecha_ingreso, comentario
                FROM correspondencia.acuses
                WHERE id_oficio = %s
                ORDER BY fecha_ingreso DESC, id_acuse DESC
            """, (int(id_oficio),))
            acuses = _filas(cursor)

            return {
                'folio': oficio[0],
                'ruta': oficio[1],
                'aprobados': aprobados,
                'acuses': acuses,
            }
    except dbapi.Error as error:
        raise RuntimeError(
            f'No se pudieron consultar los archivos del oficio: {error}'
        ) from error
    finally:
        conexion.close()


def obtener_estado_oficio(folio):
    """Devuelve el estado vigente de un oficio identificado por su folio."""
    conexion = _db().get_connection()
    try:
        with database_cursor(conexion) as cursor:
            cursor.execute("""
                SELECT e.estatus_oficio::text
                FROM correspondencia.oficios_envio o
                JOIN correspondencia.oficios_estatus oe
                  ON oe.id_oficio = o.id_oficio AND oe.activo = TRUE
                JOIN correspondencia.estatus_oficios e
                  ON e.id_estatus = oe.id_estatus
                WHERE o.folio = %s
                ORDER BY oe.fecha_modificacion DESC,
                         oe.id_oficio_estatus DESC
                LIMIT 1
            """, (str(folio),))
            fila = cursor.fetchone()
            # Un folio recién reservado aún vive en borradores y no tiene
            # registro en oficios_envio. None significa pendiente de captura,
            # no un estado desconocido ni un avance dentro del flujo.
            return str(fila[0]) if fila else None
    except dbapi.Error as error:
        raise RuntimeError(
            f'No se pudo consultar el estado del oficio {folio}: {error}'
        ) from error
    finally:
        conexion.close()


def obtener_historial_estados(id_oficio, correo=None, validar_area=False):
    """Devuelve el historial de estados, del más reciente al más antiguo."""
    conexion = _db().get_connection()
    try:
        with database_cursor(conexion) as cursor:
            if validar_area:
                _validar_acceso_area(cursor, id_oficio, correo)
            cursor.execute("""
                SELECT e.estatus_oficio::text AS estado,
                       oe.fecha_modificacion, oe.activo
                FROM correspondencia.oficios_estatus oe
                JOIN correspondencia.estatus_oficios e
                  ON e.id_estatus = oe.id_estatus
                WHERE oe.id_oficio = %s
                ORDER BY oe.fecha_modificacion DESC,
                         oe.id_oficio_estatus DESC
            """, (int(id_oficio),))
            return _filas(cursor)
    except dbapi.Error as error:
        raise RuntimeError(
            f'No se pudo consultar el historial de estados: {error}'
        ) from error
    finally:
        conexion.close()


def _actualizar_rutas_adjuntos(cursor, id_oficio, origen, destino):
    """Actualiza en PostgreSQL las rutas de aprobaciones y acuses trasladados."""
    tablas = (
        ('aprobados', 'id_aprobado'),
        ('acuses', 'id_acuse'),
    )
    for tabla, columna_id in tablas:
        cursor.execute(
            f"SELECT {columna_id}, ruta FROM correspondencia.{tabla} "
            "WHERE id_oficio = %s AND ruta IS NOT NULL",
            (int(id_oficio),),
        )
        for identificador, ruta in cursor.fetchall():
            try:
                relativa = Path(str(ruta)).expanduser().relative_to(origen)
            except ValueError:
                continue
            nueva_ruta = destino / relativa
            cursor.execute(
                f"UPDATE correspondencia.{tabla} SET ruta = %s "
                f"WHERE {columna_id} = %s",
                (str(nueva_ruta), identificador),
            )


def _restaurar_carpeta(movimiento):
    """Intenta devolver la carpeta a su ubicación si falla la transacción SQL."""
    if not movimiento:
        return
    origen, destino = movimiento
    if destino.exists() and not origen.exists():
        origen.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(destino), str(origen))


def _revertir_cambios(movimiento_local, transferencia_sftp, causa):
    errores = []
    try:
        _restaurar_carpeta(movimiento_local)
    except OSError as error:
        errores.append(f'no se restauró la copia local: {error}')
    try:
        revertir_transferencia_oficio(transferencia_sftp)
    except (OSError, RuntimeError, ValueError) as error:
        errores.append(f'no se restauraron los archivos SFTP: {error}')
    if errores:
        raise RuntimeError(
            f'{causa}; además, {". ".join(errores)}'
        ) from causa


def _cambiar_estado(
    id_oficio, estado_nuevo, correo, tabla_archivo=None, ruta=None,
    comentario=None,
):
    """Aplica exclusivamente el siguiente estado permitido del flujo."""
    if estado_nuevo not in ESTADOS_FLUJO:
        raise ValueError(f'El estado {estado_nuevo!r} no forma parte del flujo.')

    if tabla_archivo not in (None, 'aprobados', 'acuses'):
        raise ValueError('El tipo de archivo asociado no es válido.')

    conexion = _db().get_connection()
    movimiento_local = None
    transferencia_sftp = None
    try:
        with database_transaction(conexion):
            with database_cursor(conexion) as cursor:
                _validar_acceso_area(cursor, id_oficio, correo)

                # Bloquea el oficio para evitar dos cambios simultáneos de estado.
                cursor.execute("""
                    SELECT folio, ruta
                    FROM correspondencia.oficios_envio
                    WHERE id_oficio = %s
                    FOR UPDATE
                """, (int(id_oficio),))
                oficio = cursor.fetchone()
                if not oficio:
                    raise ValueError('No se encontró el oficio solicitado.')
                folio, ruta_actual = oficio

                cursor.execute("""
                    SELECT e.estatus_oficio::text
                    FROM correspondencia.oficios_estatus oe
                    JOIN correspondencia.estatus_oficios e
                      ON e.id_estatus = oe.id_estatus
                    WHERE oe.id_oficio = %s AND oe.activo = TRUE
                    ORDER BY oe.fecha_modificacion DESC,
                             oe.id_oficio_estatus DESC
                    LIMIT 1
                    FOR UPDATE OF oe
                """, (int(id_oficio),))
                fila_estado = cursor.fetchone()
                if not fila_estado:
                    raise ValueError(
                        'El oficio no tiene un estado inicial. Debe registrarse como Creado.'
                    )
                estado_actual = str(fila_estado[0]).strip()

                _validar_transicion(estado_actual, estado_nuevo)

                if estado_nuevo == 'Aprobado':
                    if tabla_archivo != 'aprobados' or not ruta:
                        raise ValueError(
                            'Adjunta el documento de aprobación antes de marcar como aprobado.'
                        )
                elif tabla_archivo == 'aprobados':
                    raise ValueError('La aprobación solo se registra al pasar a Aprobado.')

                if estado_nuevo == 'Enviado':
                    cursor.execute(
                        "SELECT EXISTS (SELECT 1 FROM correspondencia.aprobados "
                        "WHERE id_oficio = %s)",
                        (int(id_oficio),),
                    )
                    if not cursor.fetchone()[0]:
                        raise ValueError(
                            'El oficio debe contar con un documento de aprobación antes de enviarse.'
                        )

                if estado_nuevo == 'Acusado':
                    if tabla_archivo != 'acuses':
                        raise ValueError('El acuse debe registrarse para completar el flujo.')
                    if not ruta and not str(comentario or '').strip():
                        raise ValueError(
                            'Adjunta un archivo o escribe un comentario para registrar el acuse.'
                        )
                elif tabla_archivo == 'acuses':
                    raise ValueError('El acuse solo se registra al pasar a Acusado.')

                if tabla_archivo == 'aprobados':
                    cursor.execute("""
                        INSERT INTO correspondencia.aprobados
                            (id_oficio, ruta, fecha_ingreso)
                        VALUES (%s, %s, CURRENT_TIMESTAMP)
                    """, (int(id_oficio), str(ruta)))
                elif tabla_archivo == 'acuses':
                    cursor.execute("""
                        INSERT INTO correspondencia.acuses
                            (id_oficio, ruta, fecha_ingreso, comentario)
                        VALUES (%s, %s, CURRENT_TIMESTAMP, %s)
                    """, (
                        int(id_oficio),
                        str(ruta) if ruta else None,
                        str(comentario or '').strip() or None,
                    ))

                cursor.execute("""
                    SELECT id_estatus
                    FROM correspondencia.estatus_oficios
                    WHERE LOWER(estatus_oficio::text) = LOWER(%s)
                    LIMIT 1
                """, (estado_nuevo,))
                nuevo_estatus = cursor.fetchone()
                if not nuevo_estatus:
                    raise ValueError(
                        f'No existe el estado {estado_nuevo} en PostgreSQL.'
                    )

                cursor.execute("""
                    UPDATE correspondencia.oficios_estatus
                    SET activo = FALSE
                    WHERE id_oficio = %s AND activo = TRUE
                """, (int(id_oficio),))
                cursor.execute("""
                    INSERT INTO correspondencia.oficios_estatus
                        (id_oficio, id_estatus, activo, fecha_modificacion)
                    VALUES (%s, %s, TRUE, CURRENT_TIMESTAMP)
                """, (int(id_oficio), nuevo_estatus[0]))

                ruta_nueva, transferencia_sftp = transferir_oficio_a_estado(
                    ruta_actual, folio, estado_nuevo,
                )
                if ruta_nueva != str(ruta_actual):
                    cursor.execute("""
                        UPDATE correspondencia.oficios_envio
                        SET ruta = %s
                        WHERE id_oficio = %s
                    """, (ruta_nueva, int(id_oficio)))

                if (
                    ruta_actual
                    and not PurePosixPath(str(ruta_actual)).is_absolute()
                    and Path(str(ruta_actual)).expanduser().is_dir()
                ):
                    movimiento_local = mover_carpeta_oficio(
                        ruta_actual, folio, estado_nuevo,
                    )
                    origen, destino = movimiento_local
                    _actualizar_rutas_adjuntos(
                        cursor, id_oficio, origen, destino,
                    )
    except dbapi.Error as error:
        _revertir_cambios(movimiento_local, transferencia_sftp, error)
        raise RuntimeError(
            f'No se pudo actualizar el estado del oficio: {error}'
        ) from error
    except Exception as error:
        _revertir_cambios(movimiento_local, transferencia_sftp, error)
        raise
    finally:
        conexion.close()


def marcar_enviado(id_oficio, correo):
    _cambiar_estado(id_oficio, 'Enviado', correo)


def marcar_aprobado(id_oficio, ruta, correo):
    _cambiar_estado(id_oficio, 'Aprobado', correo, 'aprobados', ruta)


def marcar_acusado(id_oficio, correo, ruta=None, comentario=None):
    _cambiar_estado(
        id_oficio, 'Acusado', correo, 'acuses', ruta, comentario,
    )
