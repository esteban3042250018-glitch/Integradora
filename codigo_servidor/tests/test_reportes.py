import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from controller.report_archive import generar_zip_oficios
from model.reportes import filtrar_registros


class ReportesTests(unittest.TestCase):
    def test_filter_includes_period_boundaries_and_selected_area_and_status(self):
        registros = [
            {
                'fecha': date(2026, 6, 1), 'estado': 'Enviado',
                'area': 'Jurídico, Tesorería',
            },
            {
                'fecha': datetime(2026, 6, 30, 12, 0), 'estado': 'Creado',
                'area': 'Jurídico',
            },
            {
                'fecha': date(2026, 7, 1), 'estado': 'Enviado',
                'area': 'Jurídico',
            },
        ]

        resultado = filtrar_registros(
            registros, date(2026, 6, 1), date(2026, 6, 30),
            estado='enviado', areas=['tesorería'],
        )

        self.assertEqual(resultado, [registros[0]])

    @patch('controller.report_archive.obtener_archivos_oficio')
    @patch('controller.report_archive.descargar_adjunto_del_servidor')
    def test_zip_downloads_office_and_all_attachments_from_sftp(
        self, descargar, obtener,
    ):
        with tempfile.TemporaryDirectory() as directorio:
            contenido = {
                '/srv/oficios/oficio.pdf': b'oficio',
                '/srv/oficios/aprobacion.pdf': b'aprobacion',
                '/srv/oficios/acuse.pdf': b'acuse',
            }

            def descargar_archivo(remoto, local):
                destino = Path(local)
                destino.write_bytes(contenido[remoto])
                return destino

            descargar.side_effect = descargar_archivo
            obtener.return_value = {
                'folio': 'IPN/01',
                'ruta': '/srv/oficios/oficio.pdf',
                'aprobados': [{'ruta': '/srv/oficios/aprobacion.pdf'}],
                'acuses': [{'ruta': '/srv/oficios/acuse.pdf'}],
            }

            ruta, cantidad = generar_zip_oficios(
                Path(directorio) / 'oficios.zip',
                [{'id_oficio': 1, 'folio': 'IPN/01'}],
                'persona@example.org',
                validar_area=True,
            )

            self.assertEqual(cantidad, 3)
            self.assertEqual(descargar.call_count, 3)
            with ZipFile(ruta) as paquete:
                self.assertEqual(len(paquete.namelist()), 3)
                self.assertEqual(
                    {paquete.read(nombre) for nombre in paquete.namelist()},
                    {b'oficio', b'aprobacion', b'acuse'},
                )
            obtener.assert_called_once_with(
                1, 'persona@example.org', validar_area=True,
            )

    @patch('controller.report_archive.obtener_archivos_oficio')
    @patch('controller.report_archive.descargar_adjunto_del_servidor')
    def test_sftp_failure_does_not_leave_a_partial_zip(
        self, descargar, obtener,
    ):
        with tempfile.TemporaryDirectory() as directorio:
            destino = Path(directorio) / 'incompleto.zip'
            descargar.side_effect = RuntimeError('SFTP sin conexión.')
            obtener.return_value = {
                'folio': 'IPN/02', 'ruta': '/srv/oficios/oficio.pdf',
                'aprobados': [], 'acuses': [],
            }

            with self.assertRaises(RuntimeError):
                generar_zip_oficios(destino, [{'id_oficio': 2}], '', False)

            self.assertFalse(destino.exists())
            self.assertEqual(list(Path(directorio).glob('*.zip.part')), [])


if __name__ == '__main__':
    unittest.main()
