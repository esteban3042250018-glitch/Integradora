"""Rutas de archivos locales y consultas de documentos en PostgreSQL."""
import os
from pathlib import Path
import re
import shutil
from uuid import uuid4

from controller.database_connection import Database_connection


def ruta_carpeta_archivos():
    configurada = os.environ.get('GESTION_INSTITUCIONAL_DOCUMENTS_DIR')
    if configurada:
        return Path(configurada).expanduser()
    return Path.home() / 'Documents' / 'GestionInstitucional' / 'Oficios'


def ruta_pdf_oficio(folio):
    nombre_seguro = re.sub(r'[\\/:*?"<>|]', '_', str(folio))
    return ruta_carpeta_archivos() / f'Oficio_{nombre_seguro}.pdf'


def ruta_docx_oficio(folio):
    nombre_seguro = re.sub(r'[\\/:*?"<>|]', '_', str(folio))
    return ruta_carpeta_archivos() / f'Oficio_{nombre_seguro}.docx'


def guardar_adjunto_oficio(local_path, folio, tipo):
    """Copia un adjunto a la carpeta local del oficio y devuelve su ruta."""
    origen = Path(local_path).expanduser()
    if not origen.is_file():
        raise ValueError(f'No se encontró el archivo seleccionado: {origen}')
    extension = origen.suffix.lower()
    extensiones_permitidas = {
        '.pdf', '.doc', '.docx', '.png', '.jpg', '.jpeg', '.webp',
    }
    if extension not in extensiones_permitidas:
        raise ValueError(
            'El archivo debe ser PDF, DOC, DOCX o una imagen PNG, JPG, JPEG o WEBP.'
        )
    prefijos = {'Aprobado': 'Aprobado', 'Acuse': 'Acuse'}
    if tipo not in prefijos:
        raise ValueError('El tipo de adjunto no es válido.')
    folio_seguro = re.sub(r'[^A-Za-z0-9._-]+', '_', str(folio)).strip('._-')
    if not folio_seguro:
        raise ValueError('El folio del oficio no es válido.')

    carpeta = ruta_carpeta_archivos() / 'Adjuntos'
    carpeta.mkdir(parents=True, exist_ok=True)
    destino = carpeta / (
        f'{prefijos[tipo]}_{folio_seguro}_{uuid4().hex}{extension}'
    )
    shutil.copy2(origen, destino)
    return destino.resolve()


def obtener_documento(folio, usuario_id):
    if not usuario_id:
        raise ValueError('No se pudo identificar la cuenta autenticada.')
    return Database_connection().obtener_borrador(folio, usuario_id)


def listar_pdfs_locales():
    documentos = Database_connection().listar_pdfs_locales()
    return [
        documento for documento in documentos
        if Path(str(documento.get('ruta_archivo') or '')).is_file()
    ]
