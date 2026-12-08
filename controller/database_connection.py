from contextlib import contextmanager
from datetime import date
import ssl

import pg8000.dbapi as dbapi
from .config import DB_config


@contextmanager
def database_cursor(connection):
    cursor = connection.cursor()
    try:
        yield cursor
    finally:
        cursor.close()


@contextmanager
def database_transaction(connection):
    try:
        yield
    except Exception:
        connection.rollback()
        raise
    else:
        connection.commit()


def _row_as_dict(cursor, row):
    if row is None:
        return None
    return {
        column[0]: value
        for column, value in zip(cursor.description, row)
    }


def _rows_as_dicts(cursor, rows):
    return [_row_as_dict(cursor, row) for row in rows]


def _build_ssl_context(config):
    mode = str(config.get('sslmode') or 'prefer').strip().lower()
    root_cert = config.get('sslrootcert')
    client_cert = config.get('sslcert')
    client_key = config.get('sslkey')

    if mode == 'disable':
        return False
    if mode == 'allow':
        raise ValueError(
            'pg8000 no admite POSTGRES_SSLMODE=allow. Usa disable o prefer.'
        )
    if mode not in {'prefer', 'require', 'verify-ca', 'verify-full'}:
        raise ValueError(f'POSTGRES_SSLMODE no válido: {mode}')
    if mode == 'prefer' and not root_cert and not client_cert and not client_key:
        return None

    if mode in {'verify-ca', 'verify-full'} or (
        mode == 'require' and root_cert
    ):
        context = ssl.create_default_context(cafile=root_cert or None)
        context.check_hostname = mode == 'verify-full'
    else:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE

    if client_cert:
        context.load_cert_chain(client_cert, client_key)
    elif client_key:
        raise ValueError('POSTGRES_SSLKEY requiere POSTGRES_SSLCERT.')

    return context


class Database_connection:
    def __init__(self):
        self.config = DB_config

    def get_connection(self):
        host = str(self.config.get('host') or '').strip()
        if not host:
            raise ConnectionError(
                'Configura POSTGRES_HOST en .env con el nombre o la dirección '
                'del servidor PostgreSQL compartido.'
            )
        try:
            parameters = {
                key: value
                for key, value in self.config.items()
                if key not in {
                    'sslmode', 'sslrootcert', 'sslcert', 'sslkey',
                }
            }
            parameters['timeout'] = 8
            parameters['ssl_context'] = _build_ssl_context(self.config)
            conexion = dbapi.connect(**parameters)
            try:
                with database_cursor(conexion) as cursor:
                    cursor.execute("SET TIME ZONE 'America/Mexico_City'")
                conexion.commit()
            except dbapi.Error:
                conexion.close()
                raise
            return conexion
        except (dbapi.Error, OSError, ValueError) as error:
            raise ConnectionError(
                'No fue posible conectar con PostgreSQL en '
                f'{host}:{self.config.get("port", 5432)}, '
                f'base "{self.config.get("database", "postgres")}": {error}'
            ) from error

    def ejecutar_consulta(self, query, params=()):
        conexion = self.get_connection()

        try:
            with database_cursor(conexion) as cursor:
                cursor.execute(query, params)
                return _rows_as_dicts(cursor, cursor.fetchall())

        except dbapi.Error as e:
            print(f"Error en la consulta SQL: {e}")
            return None

        finally:
            conexion.close()

    def registrar_pdf_generado(
        self, folio, asunto, ruta_servidor, usuario_email,
    ):
        conexion = self.get_connection()
        try:
            with database_transaction(conexion):
                with database_cursor(conexion) as cursor:
                    cursor.execute(
                        """
                        UPDATE correspondencia.oficios_envio
                        SET asunto = %s, ruta = %s
                        WHERE folio = %s
                        """,
                        (asunto, ruta_servidor, folio),
                    )
                    if cursor.rowcount != 1:
                        raise ValueError(
                            'No se encontró el oficio registrado para guardar '
                            'la ruta SFTP del PDF.'
                        )
                    cursor.execute(
                        """
                        UPDATE correspondencia.borradores d
                        SET estado = 'PDF generado',
                            actualizado_en = CURRENT_TIMESTAMP
                        WHERE d.folio = %s
                          AND EXISTS (
                              SELECT 1
                              FROM correspondencia.areas a
                              JOIN correspondencia.area_empleado ae
                                ON ae.id_area = a.id_area AND ae.activo = TRUE
                              JOIN correspondencia.empleado em
                                ON em.id_empleado = ae.id_empleado
                               AND em.activo = TRUE
                              WHERE a.activo = TRUE
                                AND BTRIM(a.nombre) = BTRIM(d.area_emisora)
                                AND LOWER(BTRIM(em.correo))
                                    = LOWER(BTRIM(%s))
                          )
                        RETURNING usuario_id, usuario_nombre
                        """,
                        (folio, usuario_email),
                    )
                    creador = cursor.fetchone()
                    if creador is None:
                        raise ValueError(
                            'Solo un miembro activo del área emisora puede '
                            'registrar el PDF generado.'
                        )
                    cursor.execute(
                        """
                        INSERT INTO correspondencia.notificaciones
                            (folio, tipo, titulo, mensaje, creado_por)
                        VALUES (%s, 'pdf_disponible', 'Nuevo PDF disponible',
                                %s, %s)
                        ON CONFLICT (folio, tipo) DO NOTHING
                        """,
                        (
                            folio,
                            f'El PDF del oficio {folio} ya está disponible.',
                            creador[0],
                        ),
                    )
        except dbapi.Error as error:
            raise RuntimeError(
                'No se pudo guardar la ruta del PDF ni actualizar el borrador '
                f'en PostgreSQL. Detalle: {error}'
            ) from error
        finally:
            conexion.close()

    def reservar_folio(self):
        anio = date.today().year
        conexion = self.get_connection()
        try:
            with database_transaction(conexion):
                with database_cursor(conexion) as cursor:
                    cursor.execute(
                        'SELECT pg_advisory_xact_lock(%s, %s)', (18673, anio))
                    from model.folio_format import reserve_next_folio
                    return reserve_next_folio(cursor)
        except dbapi.Error as error:
            raise RuntimeError(
                'No se pudo reservar el folio en PostgreSQL. Verifica que '
                'todos los equipos usen la base compartida y que existan '
                'personalizacion.configuracion_folios, '
                'personalizacion.configuracion_formato_folio y las tablas '
                'correspondencia.borradores y oficios_envio. '
                f'Detalle: {error}'
            ) from error
        finally:
            conexion.close()

    def reservar_borrador(self, usuario_id, usuario_nombre):
        if not usuario_id:
            raise ValueError(
                'No se pudo identificar la cuenta autenticada para reservar el folio.'
            )

        anio = date.today().year
        conexion = self.get_connection()
        try:
            with database_transaction(conexion):
                with database_cursor(conexion) as cursor:
                    cursor.execute(
                        'SELECT pg_advisory_xact_lock(%s, %s)', (18673, anio))
                    from model.folio_format import reserve_next_folio
                    folio = reserve_next_folio(cursor)
                    cursor.execute(
                        """
                        INSERT INTO correspondencia.borradores
                            (folio, usuario_id, usuario_nombre)
                        VALUES (%s, %s, %s)
                        """,
                        (folio, usuario_id, usuario_nombre),
                    )
                    cursor.execute(
                        """
                        INSERT INTO correspondencia.notificaciones
                            (folio, tipo, titulo, mensaje, creado_por)
                        VALUES (%s, 'folio_en_uso', 'Folio reservado', %s, %s)
                        ON CONFLICT (folio, tipo) DO NOTHING
                        """,
                        (
                            folio,
                            f'El oficio N.º {folio} ya está en uso.',
                            usuario_id,
                        ),
                    )
                    return folio
        except dbapi.Error as error:
            raise RuntimeError(
                'No se pudo reservar el folio en PostgreSQL. Verifica la conexión '
                'y que la base existente tenga las tablas requeridas. '
                f'Detalle: {error}'
            ) from error
        finally:
            conexion.close()

    def obtener_borrador(self, folio, usuario_id, usuario_email):
        return self._consultar_borrador(folio, usuario_id, usuario_email)

    def _consultar_borrador(self, folio, usuario_id, usuario_email):
        conexion = self.get_connection()
        try:
            with database_cursor(conexion) as cursor:
                cursor.execute(
                    """
                    SELECT d.folio, d.usuario_id, d.usuario_nombre, d.asunto,
                           area_emisora, recepcion, cuerpo, estado,
                           actualizado_en
                    FROM correspondencia.borradores d
                    WHERE d.folio = %s
                      AND (
                          (
                              d.usuario_id = %s
                              AND NULLIF(BTRIM(d.area_emisora), '') IS NULL
                          )
                          OR EXISTS (
                              SELECT 1
                              FROM correspondencia.areas a
                              JOIN correspondencia.area_empleado ae
                                ON ae.id_area = a.id_area AND ae.activo = TRUE
                              JOIN correspondencia.empleado em
                                ON em.id_empleado = ae.id_empleado
                               AND em.activo = TRUE
                              WHERE a.activo = TRUE
                                AND BTRIM(a.nombre) = BTRIM(d.area_emisora)
                                AND LOWER(BTRIM(em.correo))
                                    = LOWER(BTRIM(%s))
                          )
                      )
                    """,
                    (folio, usuario_id, usuario_email),
                )
                return _row_as_dict(cursor, cursor.fetchone())
        except dbapi.Error as error:
            raise RuntimeError(
                'No se pudo recuperar el borrador de PostgreSQL. '
                'Verifica la conexión y que la base existente tenga las tablas '
                f'requeridas. Detalle: {error}'
            ) from error
        finally:
            conexion.close()

    def listar_borradores(self, usuario_id, usuario_email):
        conexion = self.get_connection()
        try:
            with database_cursor(conexion) as cursor:
                cursor.execute(
                    """
                    SELECT d.folio, d.asunto, d.estado, d.actualizado_en
                    FROM correspondencia.borradores d
                    WHERE d.estado IN ('Borrador', 'Creado')
                      AND (
                          (
                              d.usuario_id = %s
                              AND NULLIF(BTRIM(d.area_emisora), '') IS NULL
                          )
                          OR EXISTS (
                              SELECT 1
                              FROM correspondencia.areas a
                              JOIN correspondencia.area_empleado ae
                                ON ae.id_area = a.id_area AND ae.activo = TRUE
                              JOIN correspondencia.empleado em
                                ON em.id_empleado = ae.id_empleado
                               AND em.activo = TRUE
                              WHERE a.activo = TRUE
                                AND BTRIM(a.nombre) = BTRIM(d.area_emisora)
                                AND LOWER(BTRIM(em.correo))
                                    = LOWER(BTRIM(%s))
                          )
                      )
                    ORDER BY d.actualizado_en DESC
                    """,
                    (usuario_id, usuario_email),
                )
                return _rows_as_dicts(cursor, cursor.fetchall())
        except dbapi.Error as error:
            raise RuntimeError(
                'No se pudieron consultar los borradores. Verifica la conexión '
                'y que la base existente tenga las tablas requeridas. '
                f'Detalle: {error}'
            ) from error
        finally:
            conexion.close()

    def guardar_borrador(
        self, folio, usuario_id, asunto, area_emisora, recepcion, cuerpo,
        usuario_email,
    ):
        self._actualizar_borrador(
            folio, usuario_id, asunto, area_emisora, recepcion, cuerpo,
            usuario_email, 'Borrador',
        )

    def _actualizar_borrador(
        self, folio, usuario_id, asunto, area_emisora, recepcion, cuerpo,
        usuario_email, nuevo_estado,
    ):
        conexion = self.get_connection()
        try:
            with database_transaction(conexion):
                with database_cursor(conexion) as cursor:
                    cursor.execute(
                        """
                        UPDATE correspondencia.borradores d
                        SET asunto = %s,
                            area_emisora = CASE
                                WHEN NULLIF(BTRIM(d.area_emisora), '') IS NULL
                                 AND NULLIF(BTRIM(%s), '') IS NOT NULL
                                THEN BTRIM(%s)
                                ELSE d.area_emisora
                            END,
                            recepcion = %s,
                            cuerpo = %s,
                            estado = %s,
                            actualizado_en = CURRENT_TIMESTAMP
                        WHERE d.folio = %s
                          AND d.estado IN ('Borrador', 'Creado')
                          AND (
                              (
                                  d.usuario_id = %s
                                  AND NULLIF(BTRIM(d.area_emisora), '') IS NULL
                                  AND (
                                      NULLIF(BTRIM(%s), '') IS NULL
                                      OR EXISTS (
                                          SELECT 1
                                          FROM correspondencia.areas a
                                          JOIN correspondencia.area_empleado ae
                                            ON ae.id_area = a.id_area
                                           AND ae.activo = TRUE
                                          JOIN correspondencia.empleado em
                                            ON em.id_empleado = ae.id_empleado
                                           AND em.activo = TRUE
                                          WHERE a.activo = TRUE
                                            AND BTRIM(a.nombre) = BTRIM(%s)
                                            AND LOWER(BTRIM(em.correo))
                                                = LOWER(BTRIM(%s))
                                      )
                                  )
                              )
                              OR EXISTS (
                                  SELECT 1
                                  FROM correspondencia.areas a
                                  JOIN correspondencia.area_empleado ae
                                    ON ae.id_area = a.id_area AND ae.activo = TRUE
                                  JOIN correspondencia.empleado em
                                    ON em.id_empleado = ae.id_empleado
                                   AND em.activo = TRUE
                                  WHERE a.activo = TRUE
                                    AND BTRIM(a.nombre) = BTRIM(d.area_emisora)
                                    AND BTRIM(a.nombre) = BTRIM(%s)
                                    AND LOWER(BTRIM(em.correo))
                                        = LOWER(BTRIM(%s))
                              )
                          )
                        """,
                        (
                            asunto, area_emisora, area_emisora, recepcion, cuerpo,
                            nuevo_estado, folio, usuario_id, area_emisora,
                            area_emisora, usuario_email, area_emisora,
                            usuario_email,
                        ),
                    )
                    if cursor.rowcount != 1:
                        raise ValueError(
                            'No se encontró un borrador editable para tu área '
                            'o no tienes permiso para modificarlo.'
                        )
        except dbapi.Error as error:
            raise RuntimeError(
                'No se pudo guardar el borrador en PostgreSQL. '
                f'Detalle: {error}'
            ) from error
        finally:
            conexion.close()

    def registrar_oficio_enviado(
        self, folio, asunto, fecha, ruta, area_emisora, recepcion,
        usuario_email,
    ):
        """Registra el oficio definitivo y su área emisora en PostgreSQL."""
        conexion = self.get_connection()
        try:
            with database_transaction(conexion):
                with database_cursor(conexion) as cursor:
                    cursor.execute(
                        """
                        SELECT EXISTS (
                            SELECT 1
                            FROM correspondencia.borradores d
                            JOIN correspondencia.areas a
                              ON BTRIM(a.nombre) = BTRIM(d.area_emisora)
                             AND a.activo = TRUE
                            JOIN correspondencia.area_empleado ae
                              ON ae.id_area = a.id_area AND ae.activo = TRUE
                            JOIN correspondencia.empleado em
                              ON em.id_empleado = ae.id_empleado
                             AND em.activo = TRUE
                            WHERE d.folio = %s
                              AND d.estado IN ('Borrador', 'Creado')
                              AND BTRIM(d.area_emisora) = BTRIM(%s)
                              AND LOWER(BTRIM(em.correo))
                                  = LOWER(BTRIM(%s))
                        )
                        """,
                        (folio, area_emisora, usuario_email),
                    )
                    if not cursor.fetchone()[0]:
                        raise PermissionError(
                            'Solo un miembro activo del área emisora puede '
                            'registrar este oficio.'
                        )
                    cursor.execute(
                        """SELECT id_area FROM correspondencia.areas
                           WHERE BTRIM(nombre) = BTRIM(%s)
                             AND activo = TRUE""",
                        (area_emisora,),
                    )
                    area = cursor.fetchone()
                    if not area:
                        raise ValueError(
                            f'El área emisora "{area_emisora}" no existe o está inactiva.'
                        )

                    cursor.execute(
                        "SELECT id_prioridad FROM correspondencia.prioridad "
                        "WHERE id_prioridad = 1"
                    )
                    if not cursor.fetchone():
                        raise ValueError(
                            'No existe la prioridad con id 1 en correspondencia.prioridad.'
                        )

                    cursor.execute(
                        """
                        INSERT INTO correspondencia.oficios_envio
                            (folio, asunto, fecha, id_prioridad, ruta,
                             estatus_actividad, recepcion)
                        VALUES (%s, %s, %s, 1, %s, 'Activo', %s)
                        RETURNING id_oficio
                        """,
                        (folio, asunto, fecha, ruta, recepcion),
                    )
                    id_oficio = cursor.fetchone()[0]
                    cursor.execute(
                        """
                        SELECT id_estatus
                        FROM correspondencia.estatus_oficios
                        WHERE estatus_oficio = 'Creado'
                        """
                    )
                    estado = cursor.fetchone()
                    if not estado:
                        raise ValueError(
                            "No existe el estado 'Creado' en correspondencia.estatus_oficios. "
                            "Ejecuta primero la migración SQL de estados."
                        )
                    cursor.execute(
                        """
                        INSERT INTO correspondencia.oficios_estatus
                            (id_oficio, id_estatus, activo, fecha_modificacion)
                        VALUES (%s, %s, TRUE, CURRENT_TIMESTAMP)
                        """,
                        (id_oficio, estado[0]),
                    )
                    cursor.execute(
                        """
                        INSERT INTO correspondencia.oficios_area_emision
                            (id_oficio, id_area)
                        VALUES (%s, %s)
                        """,
                        (id_oficio, area[0]),
                    )
                    return id_oficio
        except dbapi.Error as error:
            raise RuntimeError(
                'No se pudo registrar el oficio enviado en PostgreSQL. '
                f'Detalle: {error}'
            ) from error
        finally:
            conexion.close()

    def finalizar_borrador(
        self, folio, usuario_id, asunto, area_emisora, recepcion, cuerpo,
        usuario_email,
    ):
        self._actualizar_borrador(
            folio, usuario_id, asunto, area_emisora, recepcion, cuerpo,
            usuario_email, 'Creado',
        )

    def contar_notificaciones_no_leidas(self, usuario_id):
        conexion = self.get_connection()
        try:
            with database_cursor(conexion) as cursor:
                cursor.execute(
                    """
                    SELECT COUNT(*)
                    FROM correspondencia.notificaciones n
                    LEFT JOIN correspondencia.notificaciones_leidas l
                      ON l.notificacion_id = n.id AND l.usuario_id = %s
                    WHERE l.notificacion_id IS NULL
                    """,
                    (usuario_id,),
                )
                return cursor.fetchone()[0]
        except dbapi.Error as error:
            raise RuntimeError(
                'No se pudo consultar el contador de notificaciones. '
                f'Detalle: {error}'
            ) from error
        finally:
            conexion.close()

    def listar_notificaciones(self, usuario_id, limite=50):
        conexion = self.get_connection()
        try:
            with database_cursor(conexion) as cursor:
                cursor.execute(
                    """
                    SELECT n.id, n.folio, n.titulo, n.mensaje,
                           n.creada_en,
                           (l.notificacion_id IS NOT NULL) AS leida
                    FROM correspondencia.notificaciones n
                    LEFT JOIN correspondencia.notificaciones_leidas l
                      ON l.notificacion_id = n.id AND l.usuario_id = %s
                    ORDER BY n.creada_en DESC
                    LIMIT %s
                    """,
                    (usuario_id, limite),
                )
                return _rows_as_dicts(cursor, cursor.fetchall())
        except dbapi.Error as error:
            raise RuntimeError(
                'No se pudieron cargar las notificaciones. '
                f'Detalle: {error}'
            ) from error
        finally:
            conexion.close()

    def marcar_notificaciones_leidas(self, usuario_id, notificacion_ids):
        if not notificacion_ids:
            return
        conexion = self.get_connection()
        try:
            with database_transaction(conexion):
                with database_cursor(conexion) as cursor:
                    cursor.execute(
                        """
                        INSERT INTO correspondencia.notificaciones_leidas
                            (notificacion_id, usuario_id)
                        SELECT n.id, %s
                        FROM correspondencia.notificaciones n
                        WHERE n.id = ANY(%s)
                        ON CONFLICT (notificacion_id, usuario_id) DO NOTHING
                        """,
                        (usuario_id, notificacion_ids),
                    )
        except dbapi.Error as error:
            raise RuntimeError(
                'No se pudieron marcar las notificaciones como leídas. '
                f'Detalle: {error}'
            ) from error
        finally:
            conexion.close()
