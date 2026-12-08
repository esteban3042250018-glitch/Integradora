"""Transfer generated files to the configured server using SFTP."""
import base64
from contextlib import contextmanager
from datetime import datetime
import errno
import hashlib
import hmac
import posixpath
import re
import shutil
import stat
import tempfile
from pathlib import Path, PurePosixPath
from uuid import uuid4

import paramiko

from controller.app_paths import user_data_dir
from controller.config import load_sftp_config

EXTENSIONES_ADJUNTOS = frozenset({
    '.pdf', '.doc', '.docx', '.png', '.jpg', '.jpeg', '.webp',
})
DIRECTORIOS_ADJUNTOS = {
    'Aprobado': '/var/www/documentos_aprobado',
    'Acuse': '/var/www/documentos_acuse',
    'Enviado': '/var/www/documentos_enviado',
}
DIRECTORIOS_ESTADO = {
    'Aprobado': DIRECTORIOS_ADJUNTOS['Aprobado'],
    'Acusado': DIRECTORIOS_ADJUNTOS['Acuse'],
    'Enviado': DIRECTORIOS_ADJUNTOS['Enviado'],
}


def _host_key_fingerprint_matches(host_key, expected):
    expected = expected.strip()
    if expected.lower().startswith('sha256:'):
        actual = base64.b64encode(
            hashlib.sha256(host_key.asbytes()).digest()
        ).decode('ascii').rstrip('=')
        return hmac.compare_digest(
            actual, expected.split(':', 1)[1].rstrip('=')
        )

    if re.fullmatch(r'(?:[0-9a-fA-F]{2}:){15}[0-9a-fA-F]{2}', expected):
        actual = ':'.join(
            f'{value:02x}' for value in host_key.get_fingerprint()
        )
        return hmac.compare_digest(actual.lower(), expected.lower())

    return False


@contextmanager
def _sftp_session(config=None):
    settings = config if config is not None else load_sftp_config()
    host = str(settings.get('host') or '').strip()
    username = str(settings.get('username') or '').strip()
    password = settings.get('password') or ''
    remote_dir = str(settings.get('remote_dir') or '').strip()
    fingerprint = str(settings.get('host_key_fingerprint') or '').strip()
    try:
        port = int(settings.get('port') or 22)
    except (TypeError, ValueError) as error:
        raise ValueError('SFTP_PORT debe ser un número válido.') from error

    if not host or not username or not password or not remote_dir:
        raise RuntimeError(
            'Configura SFTP_HOST, SFTP_USER, SFTP_PASSWORD y '
            'SFTP_REMOTE_DIR en .env.'
        )
    if not fingerprint:
        raise RuntimeError(
            'Configura SFTP_HOST_KEY_FINGERPRINT en .env para validar el servidor.'
        )

    remote_directory = PurePosixPath(remote_dir)
    if not remote_directory.is_absolute() or '..' in remote_directory.parts:
        raise ValueError('SFTP_REMOTE_DIR debe ser una ruta absoluta del servidor.')

    transport = None
    sftp = None
    try:
        transport = paramiko.Transport((host, port))
        transport.start_client(timeout=20)
        host_key = transport.get_remote_server_key()
        if not _host_key_fingerprint_matches(host_key, fingerprint):
            raise RuntimeError(
                'La huella del servidor SFTP no coincide con '
                'SFTP_HOST_KEY_FINGERPRINT.'
            )
        transport.auth_password(username=username, password=password)
        if not transport.is_authenticated():
            raise RuntimeError('El servidor SFTP rechazó la autenticación.')

        sftp = paramiko.SFTPClient.from_transport(transport)
    except RuntimeError:
        if sftp is not None:
            sftp.close()
        if transport is not None:
            transport.close()
        raise
    except (OSError, paramiko.SSHException) as error:
        if sftp is not None:
            sftp.close()
        if transport is not None:
            transport.close()
        raise RuntimeError(
            f'No se pudo conectar con el servidor SFTP: {error}'
        ) from error

    try:
        yield sftp, remote_directory
    finally:
        if sftp is not None:
            sftp.close()
        if transport is not None:
            transport.close()


def upload_file_to_server(local_path, config=None):
    """Upload a file to SFTP and return its absolute remote path."""
    source = Path(local_path).expanduser()
    if not source.is_file():
        raise ValueError(f'No se encontró el archivo que se va a transferir: {source}')
    with _sftp_session(config) as (sftp, remote_directory):
        try:
            directory_attributes = sftp.stat(str(remote_directory))
        except (OSError, paramiko.SSHException) as error:
            raise RuntimeError(
                f'No se pudo acceder a la carpeta SFTP '
                f'"{remote_directory}": {error}. Verifica que exista y que '
                'la cuenta SFTP tenga permisos.'
            ) from error
        if not stat.S_ISDIR(directory_attributes.st_mode):
            raise RuntimeError(
                f'La ruta SFTP "{remote_directory}" no es una carpeta.'
            )
        remote_path = posixpath.join(str(remote_directory), source.name)
        try:
            uploaded = sftp.put(str(source), remote_path, confirm=True)
        except (OSError, paramiko.SSHException) as error:
            raise RuntimeError(
                f'No se pudo guardar el archivo en "{remote_path}": {error}. '
                'Verifica los permisos de escritura de la carpeta SFTP.'
            ) from error
        if uploaded.st_size != source.stat().st_size:
            raise RuntimeError(
                'El archivo transferido al servidor no coincide en tamaño.'
            )
        return remote_path


def _directorios_estado(settings):
    configured = settings.get('state_dirs') or {}
    attachment_dirs = settings.get('attachment_dirs') or {}
    roots = {
        'Creado': configured.get('Creado') or settings.get('remote_dir'),
        'Aprobado': (
            configured.get('Aprobado')
            or attachment_dirs.get('Aprobado')
            or DIRECTORIOS_ESTADO['Aprobado']
        ),
        'Enviado': (
            configured.get('Enviado')
            or attachment_dirs.get('Enviado')
            or DIRECTORIOS_ESTADO['Enviado']
        ),
        'Acusado': (
            configured.get('Acusado')
            or attachment_dirs.get('Acuse')
            or DIRECTORIOS_ESTADO['Acusado']
        ),
    }
    directories = {}
    for state, value in roots.items():
        path = PurePosixPath(str(value or '').strip())
        if not path.is_absolute() or '..' in path.parts:
            raise ValueError(
                f'La carpeta SFTP para el estado {state} debe ser una ruta absoluta válida.'
            )
        directories[state] = path
    return directories


def upload_oficio_file(local_path, estado='Creado', config=None):
    """Publica el archivo principal en la carpeta SFTP de su estado."""
    settings = dict(config if config is not None else load_sftp_config())
    directorios = _directorios_estado(settings)
    if estado not in directorios:
        raise ValueError(f'No existe una carpeta SFTP para el estado {estado!r}.')
    settings['remote_dir'] = str(directorios[estado])
    return upload_file_to_server(local_path, settings)


def transferir_oficio_a_estado(ruta_actual, folio, estado, config=None):
    """Traslada los archivos principales; el estado Acusado conserva Enviado."""
    settings = dict(config if config is not None else load_sftp_config())
    directorios = _directorios_estado(settings)
    if estado not in directorios:
        raise ValueError(f'No existe una carpeta SFTP para el estado {estado!r}.')
    # El acuse es un adjunto independiente; el oficio principal permanece en Enviado.
    estado_archivos = 'Enviado' if estado == 'Acusado' else estado
    target_directory = directorios[estado_archivos]
    texto_ruta = str(ruta_actual or '').strip()
    if not texto_ruta:
        raise ValueError('El oficio no tiene un archivo principal registrado.')

    remote_file = PurePosixPath(texto_ruta)
    if remote_file.is_absolute():
        allowed_roots = set(directorios.values())
        if (
            '..' in remote_file.parts
            or remote_file.parent not in allowed_roots
            or remote_file.suffix.lower() not in {'.pdf', '.docx'}
        ):
            raise ValueError(
                'La ruta principal del oficio no corresponde a una carpeta '
                'de estado configurada en SFTP.'
            )
        settings['remote_dir'] = str(remote_file.parent)
        if remote_file.parent == target_directory:
            return str(remote_file), None

        movimientos = []
        try:
            with _sftp_session(settings) as (sftp, _remote_directory):
                attributes = sftp.stat(str(target_directory))
                if not stat.S_ISDIR(attributes.st_mode):
                    raise RuntimeError(
                        f'La ruta SFTP "{target_directory}" no es una carpeta.'
                    )
                nombres = {
                    item.filename
                    for item in sftp.listdir_attr(str(remote_file.parent))
                    if not stat.S_ISDIR(item.st_mode)
                }
                candidatos = [remote_file]
                if remote_file.stem.casefold().startswith('oficio_'):
                    for extension in ('.pdf', '.docx'):
                        companion = remote_file.with_suffix(extension)
                        if (
                            companion != remote_file
                            and companion.name in nombres
                        ):
                            candidatos.append(companion)
                for source in candidatos:
                    destination = target_directory / source.name
                    try:
                        sftp.stat(str(destination))
                    except OSError as error:
                        if error.errno not in (errno.ENOENT, 2):
                            raise
                    else:
                        raise FileExistsError(
                            f'Ya existe el archivo de oficio en SFTP: {destination}'
                        )
                    sftp.rename(str(source), str(destination))
                    movimientos.append((str(source), str(destination)))
        except (OSError, paramiko.SSHException) as error:
            if movimientos:
                try:
                    _restaurar_archivos_sftp(movimientos, settings)
                except (OSError, RuntimeError, paramiko.SSHException) as rollback_error:
                    raise RuntimeError(
                        f'Falló el traslado SFTP y no se pudieron restaurar '
                        f'todos los archivos: {rollback_error}'
                    ) from error
            raise RuntimeError(
                f'No se pudo mover el oficio a la carpeta SFTP de {estado}: {error}'
            ) from error

        nueva_ruta = str(target_directory / remote_file.name)
        return nueva_ruta, {'tipo': 'movimiento', 'archivos': movimientos}

    local_path = Path(texto_ruta).expanduser()
    if local_path.is_dir():
        archivos = sorted(
            archivo for archivo in local_path.iterdir()
            if archivo.is_file()
            and archivo.suffix.lower() in {'.pdf', '.docx'}
            and archivo.stem.casefold().startswith('oficio_')
        )
    elif (
        local_path.is_file()
        and local_path.suffix.lower() in {'.pdf', '.docx'}
    ):
        archivos = [local_path]
    else:
        archivos = []
    if not archivos:
        raise FileNotFoundError(
            f'No se encontró el PDF o Word principal del oficio {folio} '
            'para publicarlo en SFTP.'
        )

    settings['remote_dir'] = str(target_directory)
    cargados = []
    try:
        with _sftp_session(settings) as (sftp, remote_directory):
            attributes = sftp.stat(str(remote_directory))
            if not stat.S_ISDIR(attributes.st_mode):
                raise RuntimeError(
                    f'La ruta SFTP "{remote_directory}" no es una carpeta.'
                )
            for source in archivos:
                destination = posixpath.join(
                    str(remote_directory), source.name,
                )
                uploaded = sftp.put(str(source), destination, confirm=True)
                if uploaded.st_size != source.stat().st_size:
                    raise RuntimeError(
                        'El archivo transferido al servidor no coincide en tamaño.'
                    )
                cargados.append(destination)
    except (OSError, paramiko.SSHException, RuntimeError) as error:
        if cargados:
            try:
                _eliminar_archivos_sftp(cargados, settings)
            except (OSError, RuntimeError, paramiko.SSHException) as rollback_error:
                raise RuntimeError(
                    f'Falló la publicación y no se pudieron limpiar todos '
                    f'los archivos SFTP: {rollback_error}'
                ) from error
        raise RuntimeError(
            f'No se pudo publicar el oficio en la carpeta SFTP de {estado}: {error}'
        ) from error

    extension_preferida = '.pdf'
    principal = next(
        (archivo for archivo in archivos
         if archivo.suffix.lower() == extension_preferida),
        archivos[0],
    )
    remote_primary = posixpath.join(
        str(target_directory), principal.name,
    )
    return remote_primary, {'tipo': 'publicacion', 'archivos': cargados}


def revertir_transferencia_oficio(operacion, config=None):
    """Revierte un traslado/publicación preparado antes de una transacción SQL."""
    if not operacion:
        return
    settings = dict(config if config is not None else load_sftp_config())
    if operacion['tipo'] == 'movimiento':
        _restaurar_archivos_sftp(operacion['archivos'], settings)
    elif operacion['tipo'] == 'publicacion':
        _eliminar_archivos_sftp(operacion['archivos'], settings)
    else:
        raise ValueError('La operación de transferencia SFTP no es válida.')


def _restaurar_archivos_sftp(movimientos, settings):
    with _sftp_session(settings) as (sftp, _remote_directory):
        for origen, destino in reversed(movimientos):
            sftp.rename(destino, origen)


def _eliminar_archivos_sftp(rutas, settings):
    with _sftp_session(settings) as (sftp, _remote_directory):
        for ruta in reversed(rutas):
            sftp.remove(ruta)


def upload_adjunto_oficio(local_path, folio, tipo, config=None):
    """Sube un adjunto con nombre único y asociado al folio indicado."""
    source = Path(local_path).expanduser()
    if not source.is_file():
        raise ValueError(f'No se encontró el archivo seleccionado: {source}')
    extension = source.suffix.lower()
    if extension not in EXTENSIONES_ADJUNTOS:
        raise ValueError(
            'El archivo debe ser PDF, DOC, DOCX o una imagen PNG, JPG, JPEG o WEBP.'
        )
    prefijos = {'Aprobado': 'Aprobado', 'Acuse': 'Acuse', 'Enviado': 'Enviado'}
    if tipo not in prefijos:
        raise ValueError('El tipo de adjunto no es válido.')
    folio_seguro = re.sub(r'[^A-Za-z0-9._-]+', '_', str(folio)).strip('._-')
    if not folio_seguro:
        raise ValueError('El folio del oficio no es válido.')

    nombre = (
        f'{prefijos[tipo]}_{folio_seguro}_{uuid4().hex}{extension}'
    )
    settings = dict(config if config is not None else load_sftp_config())
    directorios_configurados = settings.get('attachment_dirs') or {}
    directorio = PurePosixPath(
        str(
            directorios_configurados.get(tipo)
            or DIRECTORIOS_ADJUNTOS[tipo]
        ).strip()
    )
    if not directorio.is_absolute() or '..' in directorio.parts:
        raise ValueError(
            f'La carpeta SFTP para {tipo} debe ser una ruta absoluta válida.'
        )
    settings['remote_dir'] = str(directorio)
    with tempfile.TemporaryDirectory(prefix='adjunto_oficio_') as directory:
        archivo_temporal = Path(directory) / nombre
        shutil.copy2(source, archivo_temporal)
        return upload_file_to_server(archivo_temporal, settings)


def _directorios_adjuntos(settings):
    """Return validated roots for attachments, including the legacy folder."""
    roots = {'original': settings.get('remote_dir')}
    roots.update(settings.get('state_dirs') or {})
    configured = settings.get('attachment_dirs') or {}
    roots.update({
        tipo: configured.get(tipo) or directorio
        for tipo, directorio in DIRECTORIOS_ADJUNTOS.items()
    })
    directories = {}
    for name, value in roots.items():
        path = PurePosixPath(str(value or '').strip())
        if not path.is_absolute() or '..' in path.parts:
            raise ValueError(
                f'La carpeta SFTP para {name} debe ser una ruta absoluta válida.'
            )
        directories[name] = path
    return directories


def listar_archivos_servidor(config=None):
    """List PDFs directly from the configured server folder."""
    with _sftp_session(config) as (sftp, remote_directory):
        directory_attributes = sftp.stat(str(remote_directory))
        if not stat.S_ISDIR(directory_attributes.st_mode):
            raise RuntimeError('SFTP_REMOTE_DIR no es una carpeta del servidor.')

        archivos = []
        for item in sftp.listdir_attr(str(remote_directory)):
            if not item.filename.lower().endswith('.pdf'):
                continue
            if stat.S_ISDIR(item.st_mode):
                continue
            archivos.append({
                'nombre': item.filename,
                'ruta': posixpath.join(str(remote_directory), item.filename),
                'fecha': (
                    datetime.fromtimestamp(item.st_mtime)
                    if item.st_mtime is not None else None
                ),
            })
        return sorted(
            archivos,
            key=lambda archivo: archivo['fecha'] or datetime.min,
            reverse=True,
        )


def descargar_archivo_del_servidor(remote_path, local_path, config=None):
    """Download a PDF from the configured SFTP folder to a local cache."""
    remote_file = PurePosixPath(str(remote_path))
    local_file = Path(local_path).expanduser()
    temporary = None

    settings = config if config is not None else load_sftp_config()
    directorios_permitidos = set(_directorios_estado(settings).values())
    with _sftp_session(settings) as (sftp, _remote_directory):
        if (
            not remote_file.is_absolute()
            or '..' in remote_file.parts
            or remote_file.parent not in directorios_permitidos
            or remote_file.suffix.lower() != '.pdf'
        ):
            raise ValueError(
                'La ruta registrada no corresponde a un PDF de '
                'una carpeta de estado configurada.'
            )

        local_file.parent.mkdir(parents=True, exist_ok=True)
        try:
            with tempfile.NamedTemporaryFile(
                dir=local_file.parent, suffix='.pdf.part', delete=False
            ) as file:
                temporary = Path(file.name)

            remote_attributes = sftp.stat(str(remote_file))
            if stat.S_ISDIR(remote_attributes.st_mode):
                raise ValueError('La ruta SFTP apunta a una carpeta, no a un PDF.')
            sftp.get(str(remote_file), str(temporary))
            if temporary.stat().st_size != remote_attributes.st_size:
                raise RuntimeError(
                    'El PDF descargado del servidor no coincide en tamaño.'
                )
            temporary.replace(local_file)
            return local_file
        except (OSError, paramiko.SSHException) as error:
            raise RuntimeError(
                f'No se pudo descargar el PDF del servidor: {error}'
            ) from error
        finally:
            if temporary is not None and temporary.exists():
                temporary.unlink()


def ruta_cache_pdf_servidor(nombre_archivo):
    nombre = PurePosixPath(str(nombre_archivo)).name
    nombre_seguro = re.sub(r'[\\/:*?"<>|]', '_', nombre)
    if not nombre_seguro.lower().endswith('.pdf'):
        raise ValueError('El archivo del servidor no es un PDF.')
    return user_data_dir() / 'pdf_servidor' / nombre_seguro


def descargar_adjunto_del_servidor(remote_path, local_path, config=None):
    """Descarga un adjunto del directorio SFTP configurado de forma segura."""
    remote_file = PurePosixPath(str(remote_path))
    local_file = Path(local_path).expanduser()
    settings = config if config is not None else load_sftp_config()
    directorios_permitidos = set(_directorios_adjuntos(settings).values())

    with _sftp_session(settings) as (sftp, _remote_directory):
        if (
            not remote_file.is_absolute()
            or '..' in remote_file.parts
            or remote_file.parent not in directorios_permitidos
            or remote_file.suffix.lower() not in EXTENSIONES_ADJUNTOS
        ):
            raise ValueError(
                'La ruta registrada no corresponde a un adjunto permitido '
                'de las carpetas configuradas para documentos.'
            )

        local_file.parent.mkdir(parents=True, exist_ok=True)
        temporal = None
        try:
            with tempfile.NamedTemporaryFile(
                dir=local_file.parent,
                suffix=f'{remote_file.suffix}.part',
                delete=False,
            ) as archivo:
                temporal = Path(archivo.name)

            atributos = sftp.stat(str(remote_file))
            if stat.S_ISDIR(atributos.st_mode):
                raise ValueError('La ruta SFTP apunta a una carpeta, no a un archivo.')
            sftp.get(str(remote_file), str(temporal))
            if temporal.stat().st_size != atributos.st_size:
                raise RuntimeError(
                    'El adjunto descargado no coincide en tamaño con el servidor.'
                )
            temporal.replace(local_file)
            return local_file
        except (OSError, paramiko.SSHException) as error:
            raise RuntimeError(
                f'No se pudo descargar el adjunto del servidor: {error}'
            ) from error
        finally:
            if temporal is not None and temporal.exists():
                temporal.unlink()


def ruta_cache_adjunto_servidor(nombre_archivo):
    nombre = PurePosixPath(str(nombre_archivo)).name
    nombre_seguro = re.sub(r'[\\/:*?"<>|]', '_', nombre)
    if Path(nombre_seguro).suffix.lower() not in EXTENSIONES_ADJUNTOS:
        raise ValueError('El archivo del servidor no tiene un formato permitido.')
    return user_data_dir() / 'adjuntos_servidor' / nombre_seguro
