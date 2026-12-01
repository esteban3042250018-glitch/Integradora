"""Registro local de folios y documentos."""
from contextlib import contextmanager
from datetime import datetime
import json
import os
from pathlib import Path
import re
import shutil
import time
from uuid import uuid4
from controller.app_paths import user_data_dir


def ruta_documentos():
    return user_data_dir() / 'documentos.json'


def ruta_carpeta_archivos():
    """Devuelve la carpeta raíz GestionInstitucional."""
    configurada = os.environ.get('GESTION_INSTITUCIONAL_DOCUMENTS_DIR')
    if configurada:
        return Path(configurada).expanduser()
    return Path.home() / 'Documents' / 'GestionInstitucional'


CARPETAS_POR_ESTADO = {
    'Creado': 'creados',
    'Aprobado': 'creados',
    'Enviado': 'enviados',
    'Acusado': 'acusados',
}


def _nombre_seguro_folio(folio):
    return re.sub(r'[\\/:*?"<>|]', '_', str(folio))


def ruta_carpeta_estado(estado):
    """Devuelve la carpeta que corresponde a la etapa del oficio."""
    nombre = CARPETAS_POR_ESTADO.get(str(estado or '').strip().capitalize())
    if not nombre:
        raise ValueError(f'No existe una carpeta configurada para el estado {estado!r}.')
    return ruta_carpeta_archivos() / nombre


def ruta_carpeta_oficio(folio, estado='Creado'):
    return ruta_carpeta_estado(estado) / _nombre_seguro_folio(folio)


def mover_carpeta_oficio(ruta_actual, folio, estado_nuevo):
    """Mueve la carpeta completa del oficio a su nueva etapa."""
    if not str(ruta_actual or '').strip():
        raise ValueError('El oficio no tiene una carpeta de archivos registrada.')
    origen = Path(str(ruta_actual)).expanduser()
    if origen.is_file():
        origen = origen.parent
    destino = ruta_carpeta_oficio(folio, estado_nuevo)

    if origen.resolve(strict=False) == destino.resolve(strict=False):
        return origen, destino
    if not origen.is_dir():
        raise FileNotFoundError(
            f'No se encontró la carpeta actual del oficio: {origen}'
        )
    if destino.exists():
        raise FileExistsError(
            f'Ya existe una carpeta de destino para el oficio: {destino}'
        )

    destino.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(origen), str(destino))
    return origen, destino


def ruta_pdf_oficio(folio):
    return ruta_carpeta_oficio(folio) / f'Oficio_{_nombre_seguro_folio(folio)}.pdf'


def ruta_docx_oficio(folio):
    return ruta_carpeta_oficio(folio) / f'Oficio_{_nombre_seguro_folio(folio)}.docx'


def leer_documentos(ruta=None):
    ruta = Path(ruta) if ruta is not None else ruta_documentos()
    if not ruta.exists():
        return []
    try:
        datos = json.loads(ruta.read_text(encoding='utf-8'))
    except json.JSONDecodeError as error:
        raise ValueError('El historial de documentos está dañado.') from error
    if not isinstance(datos, list) or not all(isinstance(d, dict) for d in datos):
        raise ValueError('El archivo de documentos no tiene un formato válido.')
    return datos


def _escribir_documentos(ruta, registros):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    temporal = ruta.with_name(f'{ruta.name}.{uuid4().hex}.tmp')
    try:
        temporal.write_text(json.dumps(registros, ensure_ascii=False, indent=2), encoding='utf-8')
        temporal.replace(ruta)
    finally:
        if temporal.exists():
            temporal.unlink()


@contextmanager
def _bloqueo(ruta):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    carpeta = ruta.with_name(ruta.name + '.lock')
    inicio = time.monotonic()
    while True:
        try:
            carpeta.mkdir()
            break
        except FileExistsError:
            if carpeta.exists() and time.time() - carpeta.stat().st_mtime > 60:
                try:
                    carpeta.rmdir()
                except OSError:
                    pass
            if time.monotonic() - inicio > 5:
                raise OSError('Otro proceso está usando el historial. Vuelve a intentar.')
            time.sleep(0.05)
    try:
        yield
    finally:
        try:
            carpeta.rmdir()
        except OSError:
            pass


def max_folio_local(anio, ruta=None):
    from model.administracion import obtener_configuracion_folio
    from model.folio_format import folio_number

    configuration = obtener_configuracion_folio()
    numeros = []
    for registro in leer_documentos(ruta):
        identificador = str(registro.get('folio') or registro.get('id', ''))
        numero = folio_number(identificador, configuration, anio)
        if numero is not None:
            numeros.append(numero)
    return max(numeros, default=0)


def registrar_folio_local(folio, ruta=None):
    ruta = Path(ruta) if ruta is not None else ruta_documentos()
    with _bloqueo(ruta):
        registros = leer_documentos(ruta)
        for registro in registros:
            if registro.get('folio') == folio or registro.get('id') == folio:
                return registro.copy()
        ahora = datetime.now()
        registro = {
            'id': folio,
            'folio': folio,
            'estado': 'Reservado',
            'asunto': '',
            'area_emisora': '',
            'recepcion': '',
            'cuerpo': '',
            'reservado_el': ahora.isoformat(timespec='seconds'),
        }
        registros.append(registro)
        _escribir_documentos(ruta, registros)
        return registro.copy()


def reservar_folio(ruta=None):
    anio = datetime.now().year
    maximo_local = max_folio_local(anio, ruta)
    from controller.database_connection import Database_connection

    folio = Database_connection().reservar_folio(maximo_local)
    registrar_folio_local(folio, ruta)
    return folio


def obtener_documento(folio, ruta=None):
    for registro in leer_documentos(ruta):
        if registro.get('folio') == folio or registro.get('id') == folio:
            return registro.copy()
    return None


def registrar_pdf_local(folio, ruta_pdf, ruta=None):
    ruta = Path(ruta) if ruta is not None else ruta_documentos()
    ruta_pdf = Path(ruta_pdf).expanduser().resolve()
    with _bloqueo(ruta):
        registros = leer_documentos(ruta)
        for registro in registros:
            if registro.get('folio') != folio and registro.get('id') != folio:
                continue
            registro['ruta_pdf'] = str(ruta_pdf)
            registro['pdf_generado_el'] = datetime.now().isoformat(
                timespec='seconds')
            _escribir_documentos(ruta, registros)
            return registro.copy()
    raise ValueError(f'No se encontró el documento asociado al folio {folio}.')


def guardar_documento(asunto, area_emisora, recepcion, cuerpo, ruta=None, *, folio=None):
    campos = {
        'asunto': asunto.strip(),
        'area_emisora': area_emisora.strip(),
        'recepcion': recepcion.strip(),
        'cuerpo': cuerpo.strip(),
    }
    for nombre, valor in campos.items():
        if not valor and nombre != 'cuerpo': # El cuerpo puede ser flexible pero validamos los principales
            raise ValueError('Completa el campo: ' + nombre.replace('_', ' ').capitalize())

    ruta = Path(ruta) if ruta is not None else ruta_documentos()
    if folio is None:
        folio = reservar_folio(ruta)
    with _bloqueo(ruta):
        registros = leer_documentos(ruta)
        for registro in registros:
            if registro.get('folio') != folio:
                continue
            if registro.get('estado') == 'Creado':
                if all(registro.get(nombre) == valor for nombre, valor in campos.items()):
                    return registro.copy()
                raise ValueError(f'El folio {folio} ya se utilizó para un documento.')
            registro.update(campos)
            registro['estado'] = 'Creado'
            registro['creado_el'] = datetime.now().isoformat(timespec='seconds')
            _escribir_documentos(ruta, registros)
            return registro.copy()
        raise ValueError(f'No se encontró la reserva {folio}. Regresa y reserva otro folio.')