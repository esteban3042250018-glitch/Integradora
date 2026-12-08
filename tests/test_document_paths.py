import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from model import document_store


class DocumentPathTests(unittest.TestCase):
    def test_status_folders_match_the_three_requested_directories(self):
        with tempfile.TemporaryDirectory() as temp:
            with patch.object(
                document_store, 'ruta_carpeta_archivos', return_value=Path(temp),
            ):
                self.assertEqual(
                    document_store.ruta_carpeta_oficio('IPN/01', 'Creado'),
                    Path(temp) / 'creados' / 'IPN_01',
                )
                self.assertEqual(
                    document_store.ruta_carpeta_oficio('IPN/01', 'Aprobado'),
                    Path(temp) / 'creados' / 'IPN_01',
                )
                self.assertEqual(
                    document_store.ruta_carpeta_oficio('IPN/01', 'Enviado'),
                    Path(temp) / 'enviados' / 'IPN_01',
                )
                self.assertEqual(
                    document_store.ruta_carpeta_oficio('IPN/01', 'Acusado'),
                    Path(temp) / 'acusados' / 'IPN_01',
                )

    def test_moving_an_office_keeps_its_files(self):
        with tempfile.TemporaryDirectory() as temp:
            with patch.object(
                document_store, 'ruta_carpeta_archivos', return_value=Path(temp),
            ):
                origen = document_store.ruta_carpeta_oficio('IPN/02', 'Creado')
                origen.mkdir(parents=True)
                archivo = origen / 'Oficio_IPN_02.pdf'
                archivo.write_bytes(b'pdf de prueba')

                ruta_anterior, ruta_nueva = document_store.mover_carpeta_oficio(
                    origen, 'IPN/02', 'Enviado',
                )

                self.assertEqual(ruta_anterior, origen)
                self.assertTrue(ruta_nueva.is_dir())
                self.assertEqual(
                    (ruta_nueva / archivo.name).read_bytes(), b'pdf de prueba',
                )
                self.assertFalse(origen.exists())


if __name__ == '__main__':
    unittest.main()
