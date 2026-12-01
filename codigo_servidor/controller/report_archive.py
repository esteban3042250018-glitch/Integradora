"""Creación de ZIP con los archivos de los oficios consultados."""
import re
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

from controller.sftp_storage import descargar_adjunto_del_servidor
from model.oficios import obtener_archivos_oficio


def _nombre_seguro(valor):
    nombre = re.sub(r'[\\/:*?"<>|]+', '_', str(valor or '')).strip(' ._')
    return nombre or 'sin_nombre'


def _resolver_archivo(ruta, descripcion, directorio_temporal, *, indice, principal=False):
    texto = str(ruta or '').strip()
    if not texto:
        raise FileNotFoundError(f'No hay archivo registrado para {descripcion}.')
    remoto = PurePosixPath(texto)
    if remoto.is_absolute():
        nombre = remoto.name
        if not nombre:
            raise FileNotFoundError(f'No hay archivo registrado para {descripcion}.')
        destino = directorio_temporal / f'{indice}_{_nombre_seguro(nombre)}'
        return descargar_adjunto_del_servidor(texto, destino)

    origen = Path(texto).expanduser()
    if origen.is_dir() and principal:
        candidatos = sorted(
            archivo for archivo in origen.iterdir()
            if archivo.is_file() and archivo.suffix.lower() in {
                '.pdf', '.doc', '.docx',
            }
        )
        origen = next(
            (archivo for archivo in candidatos if archivo.suffix.lower() == '.pdf'),
            candidatos[0] if candidatos else origen,
        )
    if not origen.is_file():
        raise FileNotFoundError(
            f'No se encontró el archivo requerido para {descripcion}: {origen}'
        )
    return origen


def generar_zip_oficios(destino, registros, correo, validar_area=False):
    """Empaqueta oficios, aprobaciones y acuses; falla si falta un archivo."""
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

        with tempfile.TemporaryDirectory(prefix='reporte_oficios_') as carpeta_temporal:
            directorio_temporal = Path(carpeta_temporal)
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
                            archivos.get('ruta'),
                            True,
                        ),
                    ]
                    documentos.extend(
                        (f'Aprobacion_{indice}', archivo.get('ruta'), False)
                        for indice, archivo in enumerate(archivos['aprobados'], 1)
                    )
                    documentos.extend(
                        (f'Acuse_{indice}', archivo.get('ruta'), False)
                        for indice, archivo in enumerate(archivos['acuses'], 1)
                    )

                    for indice, (tipo, ruta, principal) in enumerate(documentos, 1):
                        origen = _resolver_archivo(
                            ruta, f'{tipo} del oficio {folio}',
                            directorio_temporal, indice=indice, principal=principal,
                        )
                        nombre = _nombre_seguro(origen.name)
                        paquete.write(origen, f'{carpeta}/{tipo}_{nombre}')
                        archivos_incluidos += 1

        temporal.replace(destino)
        return destino.resolve(), archivos_incluidos
    finally:
        if temporal is not None and temporal.exists():
            temporal.unlink()
