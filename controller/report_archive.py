"""Creación de ZIP con los archivos de los oficios consultados."""
import re
import tempfile
import zipfile
from pathlib import Path, PurePosixPath
from uuid import uuid4

from controller.sftp_storage import descargar_adjunto_del_servidor
from model.oficios import obtener_archivos_oficio


def _nombre_seguro(valor):
    nombre = re.sub(r'[\\/:*?"<>|]+', '_', str(valor or '')).strip(' ._')
    return nombre or 'sin_nombre'


def _resolver_archivo(ruta, descripcion, principal=False, descarga_dir=None):
    texto = str(ruta or '').strip()
    if not texto:
        raise FileNotFoundError(f'No hay archivo registrado para {descripcion}.')
    remoto = PurePosixPath(texto)
    if remoto.is_absolute():
        if descarga_dir is None:
            raise ValueError(
                'Se requiere una carpeta temporal para descargar archivos SFTP.'
            )
        destino_local = Path(descarga_dir) / f'{uuid4().hex}_{remoto.name}'
        return descargar_adjunto_del_servidor(texto, destino_local)

    origen = Path(texto).expanduser()
    if origen.is_dir() and principal:
        candidatos = sorted(
            archivo for archivo in origen.iterdir()
            if archivo.is_file() and archivo.suffix.lower() in {
                '.pdf', '.doc', '.docx',
            }
        )
        # La carpeta contiene también aprobaciones y acuses; el oficio original
        # se identifica por el prefijo Oficio_ para no incluir un adjunto por error.
        principales = [
            archivo for archivo in candidatos
            if archivo.stem.casefold().startswith('oficio_')
        ]
        opciones = principales or candidatos
        origen = next(
            (archivo for archivo in opciones if archivo.suffix.lower() == '.pdf'),
            opciones[0] if opciones else origen,
        )
    if not origen.is_file():
        raise FileNotFoundError(
            f'No se encontró el archivo requerido para {descripcion}: {origen}'
        )
    return origen


def generar_zip_oficios(destino, registros, correo, validar_area=False):
    """Empaqueta oficios y adjuntos disponibles; los acuses pueden ser opcionales."""
    if not registros:
        raise ValueError('No hay oficios que incluir en el ZIP.')

    destino = Path(destino).expanduser()
    destino.parent.mkdir(parents=True, exist_ok=True)
    temporal = None
    archivos_incluidos = 0
    try:
        with tempfile.NamedTemporaryFile(
            dir=destino.parent, prefix='reporte_', suffix='.zip.part',
            delete=False,
        ) as archivo_temporal:
            temporal = Path(archivo_temporal.name)

        with tempfile.TemporaryDirectory(
            prefix='reporte_archivos_',
        ) as descarga_dir:
            with zipfile.ZipFile(
                temporal, mode='w', compression=zipfile.ZIP_DEFLATED,
            ) as paquete:
                for registro in registros:
                    archivos = obtener_archivos_oficio(
                        registro['id_oficio'], correo, validar_area=validar_area,
                    )
                    folio = _nombre_seguro(archivos.get('folio') or registro.get('folio'))
                    identificador = _nombre_seguro(registro.get('id_oficio'))
                    carpeta = f'oficios/{folio}_{identificador}'
                    documentos = [
                        (
                            'Oficio_principal',
                            _resolver_archivo(
                                archivos.get('ruta'), f'oficio {folio}',
                                principal=True, descarga_dir=descarga_dir,
                            ),
                        ),
                    ]
                    for indice, aprobado in enumerate(archivos['aprobados'], 1):
                        documentos.append((
                            f'Aprobacion_{indice}',
                            _resolver_archivo(
                                aprobado.get('ruta'),
                                f'aprobación {indice} del oficio {folio}',
                                descarga_dir=descarga_dir,
                            ),
                        ))
                    for indice, acuse in enumerate(archivos.get('acuses') or [], 1):
                        ruta_acuse = str(acuse.get('ruta') or '').strip()
                        if not ruta_acuse:
                            continue
                        documentos.append((
                            f'Acuse_{indice}',
                            _resolver_archivo(
                                ruta_acuse,
                                f'acuse {indice} del oficio {folio}',
                                descarga_dir=descarga_dir,
                            ),
                        ))

                    for tipo, origen in documentos:
                        nombre = _nombre_seguro(origen.name)
                        paquete.write(
                            origen, f'{carpeta}/{tipo}_{nombre}',
                        )
                        archivos_incluidos += 1

        temporal.replace(destino)
        return destino.resolve(), archivos_incluidos
    finally:
        if temporal is not None and temporal.exists():
            temporal.unlink()
