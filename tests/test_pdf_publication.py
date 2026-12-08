import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from controller.pdf_publication import publicar_pdf_oficio


class PdfPublicationTests(unittest.TestCase):
    @patch('controller.pdf_publication.Database_connection')
    @patch('controller.pdf_publication.upload_oficio_file')
    @patch('controller.pdf_publication.registrar_pdf_local')
    @patch('controller.pdf_publication.generar_pdf_oficio')
    def test_publication_uploads_generated_pdf_and_persists_remote_route(
        self, generar_pdf, registrar_local, subir, database_connection,
    ):
        registro = {
            'asunto': 'Asunto',
            'cuerpo': '<p>Contenido</p>',
            'area_emisora': 'Dirección',
            'recepcion': 'Recepción',
        }
        subir.return_value = '/srv/oficios/Oficio_123.pdf'
        database = database_connection.return_value

        with tempfile.TemporaryDirectory() as directorio:
            destino = Path(directorio) / 'Oficio_123.pdf'
            with patch(
                'controller.pdf_publication.ruta_pdf_oficio',
                return_value=destino,
            ), patch(
                'controller.pdf_publication.ruta_docx_oficio',
                return_value=destino.with_suffix('.docx'),
            ):
                ruta = publicar_pdf_oficio(
                    'IPN/123', registro, 'usuario@example.org')

        self.assertEqual(ruta, '/srv/oficios/Oficio_123.pdf')
        generar_pdf.assert_called_once_with(
            str(destino), 'IPN/123', 'Asunto', '<p>Contenido</p>',
            'Dirección', 'Recepción',
        )
        registrar_local.assert_called_once_with('IPN/123', destino)
        subir.assert_called_once_with(destino, 'Creado')
        database.registrar_pdf_generado.assert_called_once_with(
            'IPN/123', 'Asunto', '/srv/oficios/Oficio_123.pdf',
            'usuario@example.org',
        )

    @patch('controller.pdf_publication.upload_oficio_file')
    @patch('controller.pdf_publication.registrar_pdf_local')
    @patch('controller.pdf_publication.generar_pdf_oficio')
    def test_upload_failure_reports_that_local_pdf_was_kept(
        self, generar_pdf, registrar_local, subir,
    ):
        subir.side_effect = RuntimeError('SFTP fuera de línea')
        with tempfile.TemporaryDirectory() as directorio:
            destino = Path(directorio) / 'Oficio_123.pdf'
            with patch(
                'controller.pdf_publication.ruta_pdf_oficio',
                return_value=destino,
            ), patch(
                'controller.pdf_publication.ruta_docx_oficio',
                return_value=destino.with_suffix('.docx'),
            ), self.assertRaisesRegex(
                RuntimeError, 'generó localmente.*SFTP fuera de línea',
            ):
                publicar_pdf_oficio(
                    'IPN/123', {}, 'usuario@example.org')

        registrar_local.assert_called_once_with('IPN/123', destino)


if __name__ == '__main__':
    unittest.main()
