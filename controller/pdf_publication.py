"""Generate, save locally, and publish an office PDF to the shared server."""
from controller.database_connection import Database_connection
from controller.pdf_generator import generar_pdf_oficio
from controller.sftp_storage import upload_oficio_file
from model.document_store import registrar_pdf_local, ruta_docx_oficio, ruta_pdf_oficio


def publicar_pdf_oficio(folio, registro, usuario_email):
    destino = ruta_pdf_oficio(folio)
    try:
        destino.parent.mkdir(parents=True, exist_ok=True)
        generar_pdf_oficio(
            str(destino),
            folio,
            registro.get('asunto', ''),
            registro.get('cuerpo', ''),
            registro.get('area_emisora', ''),
            registro.get('recepcion', ''),
        )
        registrar_pdf_local(folio, destino)
    except (OSError, RuntimeError, ValueError) as error:
        raise RuntimeError(
            f'No se pudo generar o guardar el PDF local: {error}'
        ) from error

    try:
        archivo_word = ruta_docx_oficio(folio)
        if archivo_word.is_file():
            upload_oficio_file(archivo_word, 'Creado')
        ruta_servidor = upload_oficio_file(destino, 'Creado')
    except (OSError, RuntimeError, ValueError) as error:
        raise RuntimeError(
            f'El PDF se generó localmente ({destino}), pero no se publicó '
            f'en la carpeta SFTP del estado Creado: {error}'
        ) from error

    try:
        Database_connection().registrar_pdf_generado(
            folio,
            registro.get('asunto', ''),
            ruta_servidor,
            usuario_email,
        )
    except (ConnectionError, PermissionError, RuntimeError, ValueError) as error:
        raise RuntimeError(
            f'El PDF se subió al servidor ({ruta_servidor}), pero no se pudo '
            f'guardar su ruta en PostgreSQL: {error}'
        ) from error

    return ruta_servidor
