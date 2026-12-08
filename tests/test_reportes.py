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
    def test_zip_contains_the_office_and_all_its_attachments(self, obtener):
        with tempfile.TemporaryDirectory() as directorio:
            fuentes = {}
            for nombre, contenido in (
                ('oficio.pdf', b'oficio'),
                ('aprobacion.pdf', b'aprobacion'),
                ('acuse.pdf', b'acuse'),
            ):
                fuente = Path(directorio) / nombre
                fuente.write_bytes(contenido)
                fuentes[nombre] = fuente
            obtener.return_value = {
                'folio': 'IPN/01',
                'ruta': str(fuentes['oficio.pdf']),
                'aprobados': [{'ruta': str(fuentes['aprobacion.pdf'])}],
                'acuses': [{'ruta': str(fuentes['acuse.pdf'])}],
            }

            ruta, cantidad = generar_zip_oficios(
                Path(directorio) / 'oficios.zip',
                [{'id_oficio': 1, 'folio': 'IPN/01'}],
                'persona@example.org',
                validar_area=True,
            )

            self.assertEqual(cantidad, 3)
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
    def test_zip_selects_the_official_office_not_a_pdf_attachment(self, obtener):
        with tempfile.TemporaryDirectory() as directorio:
            carpeta = Path(directorio) / 'oficio'
            carpeta.mkdir()
            (carpeta / 'Aprobado_IPN_03.pdf').write_bytes(b'aprobacion')
            (carpeta / 'Acuse_IPN_03.pdf').write_bytes(b'acuse')
            (carpeta / 'Oficio_IPN_03.pdf').write_bytes(b'oficio original')
            obtener.return_value = {
                'folio': 'IPN/03', 'ruta': str(carpeta),
                'aprobados': [], 'acuses': [],
            }

            ruta, cantidad = generar_zip_oficios(
                Path(directorio) / 'reporte.zip',
                [{'id_oficio': 3, 'folio': 'IPN/03'}], '', False,
            )

            self.assertEqual(cantidad, 1)
            with ZipFile(ruta) as paquete:
                contenido = paquete.read(paquete.namelist()[0])
            self.assertEqual(contenido, b'oficio original')

    @patch('controller.report_archive.obtener_archivos_oficio')
    def test_missing_office_file_does_not_leave_a_partial_zip(self, obtener):
        with tempfile.TemporaryDirectory() as directorio:
            destino = Path(directorio) / 'incompleto.zip'
            obtener.return_value = {
                'folio': 'IPN/02', 'ruta': str(Path(directorio) / 'faltante.pdf'),
                'aprobados': [], 'acuses': [],
            }

            with self.assertRaises(FileNotFoundError):
                generar_zip_oficios(destino, [{'id_oficio': 2}], '', False)

            self.assertFalse(destino.exists())
            self.assertEqual(list(Path(directorio).glob('*.zip.part')), [])

    @patch('controller.report_archive.obtener_archivos_oficio')
    def test_zip_succeeds_when_accused_office_has_no_receipt_attachment(self, obtener):
        with tempfile.TemporaryDirectory() as directorio:
            oficio = Path(directorio) / 'Oficio_IPN_04.pdf'
            oficio.write_bytes(b'oficio original')
            obtener.return_value = {
                'folio': 'IPN/04',
                'ruta': str(oficio),
                'aprobados': [],
                'acuses': [{'ruta': None}],
            }

            ruta, cantidad = generar_zip_oficios(
                Path(directorio) / 'reporte.zip',
                [{'id_oficio': 4, 'folio': 'IPN/04', 'estado': 'Acusado'}],
                'persona@example.org',
                validar_area=False,
            )

            self.assertEqual(cantidad, 1)
            with ZipFile(ruta) as paquete:
                self.assertEqual(len(paquete.namelist()), 1)
                self.assertEqual(
                    paquete.read(paquete.namelist()[0]), b'oficio original',
                )

    @patch('controller.report_archive.obtener_archivos_oficio')
    def test_zip_skips_empty_receipt_paths_but_includes_valid_receipts(self, obtener):
        with tempfile.TemporaryDirectory() as directorio:
            oficio = Path(directorio) / 'Oficio_IPN_05.pdf'
            acuse = Path(directorio) / 'Acuse_IPN_05.pdf'
            oficio.write_bytes(b'oficio original')
            acuse.write_bytes(b'acuse adjunto')
            obtener.return_value = {
                'folio': 'IPN/05',
                'ruta': str(oficio),
                'aprobados': [],
                'acuses': [{'ruta': None}, {'ruta': '  '}, {'ruta': str(acuse)}],
            }

            ruta, cantidad = generar_zip_oficios(
                Path(directorio) / 'reporte.zip',
                [{'id_oficio': 5, 'folio': 'IPN/05'}],
                'persona@example.org',
                validar_area=False,
            )

            self.assertEqual(cantidad, 2)
            with ZipFile(ruta) as paquete:
                self.assertEqual(len(paquete.namelist()), 2)
                self.assertEqual(
                    {paquete.read(nombre) for nombre in paquete.namelist()},
                    {b'oficio original', b'acuse adjunto'},
                )

    @patch('controller.report_archive.descargar_adjunto_del_servidor')
    @patch('controller.report_archive.obtener_archivos_oficio')
    def test_zip_downloads_remote_files_from_sftp(
        self, obtener, descargar,
    ):
        contenido_remoto = {
            '/srv/oficios/Oficio_06.pdf': b'oficio',
            '/var/www/documentos_aprobado/Aprobado_06.pdf': b'aprobacion',
        }

        def simular_descarga(ruta_remota, ruta_local):
            ruta_local = Path(ruta_local)
            ruta_local.write_bytes(contenido_remoto[ruta_remota])
            return ruta_local

        descargar.side_effect = simular_descarga
        obtener.return_value = {
            'folio': 'IPN/06',
            'ruta': '/srv/oficios/Oficio_06.pdf',
            'aprobados': [
                {'ruta': '/var/www/documentos_aprobado/Aprobado_06.pdf'},
            ],
            'acuses': [],
        }

        with tempfile.TemporaryDirectory() as directorio:
            ruta, cantidad = generar_zip_oficios(
                Path(directorio) / 'remoto.zip',
                [{'id_oficio': 6, 'folio': 'IPN/06'}],
                'persona@example.org',
                validar_area=False,
            )

            self.assertEqual(cantidad, 2)
            with ZipFile(ruta) as paquete:
                self.assertEqual(
                    {paquete.read(nombre) for nombre in paquete.namelist()},
                    {b'oficio', b'aprobacion'},
                )

        self.assertEqual(
            [llamada.args[0] for llamada in descargar.call_args_list],
            list(contenido_remoto),
        )


if __name__ == '__main__':
    unittest.main()
