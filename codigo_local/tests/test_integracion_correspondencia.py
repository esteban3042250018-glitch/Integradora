import types
import unittest
from unittest.mock import Mock, patch

from model.microsoft_mail import (
    _clave_folio, _inbox_url, _mensajes_con_folio, extraer_folio,
    marcar_correo_leido,
    obtener_correos_graph,
)
from model.folio_format import build_configuration


class CorrespondenciaIntegradaTests(unittest.TestCase):
    def test_detecta_folios_reales_y_omite_mensajes_sin_folio(self):
        self.assertEqual(extraer_folio('Oficio IPN/cvdrd/070/2026'), 'IPN/cvdrd/070/2026')
        self.assertIsNone(extraer_folio('Hola, buen día'))

    def test_detecta_folio_con_formato_personalizado(self):
        configuration = build_configuration(
            'DG/{numero}-OF/{ano}', 5, 'Arial', 10)

        self.assertEqual(
            extraer_folio('Solicitud referente a DG/00023-OF/2026', configuration),
            'DG/00023-OF/2026',
        )

    @patch('model.microsoft_mail.CONFIG', return_value='')
    def test_rejects_legacy_folio_after_format_change(self, _config):
        configuration = build_configuration(
            'TEXTO-{ano}-{numero}-tEXTO', 3, 'Arial', 10)

        self.assertIsNone(
            extraer_folio('Oficio IPN/CVDRD/070/2026', configuration),
        )

    def test_normaliza_ceros_en_folios_personalizados(self):
        configuration = build_configuration(
            'DG/{numero}-OF/{ano}', 3, 'Arial', 10)
        self.assertEqual(
            _clave_folio('DG/0007-OF/2026', configuration),
            _clave_folio('DG/007-OF/2026', configuration),
        )

    def test_normaliza_folios_equivalentes(self):
        self.assertEqual(_clave_folio('IPN/CVDRD/0050/2026'),
                         _clave_folio('IPN/cvdrd/050/2026'))

    def test_preserva_todos_los_correos_repetidos_y_orden(self):
        mensajes = [
            {'subject': 'IPN/cvdrd/050/2026', 'receivedDateTime': '2026-11-09T12:00:00Z'},
            {'subject': 'Sin folio', 'receivedDateTime': '2026-11-09T13:00:00Z'},
            {'subject': 'IPN/CVDRD/0050/2026', 'receivedDateTime': '2026-11-09T14:00:00Z'},
            {'subject': 'IPN/CVDRD/051/2026', 'receivedDateTime': '2026-11-09T15:00:00Z'},
        ]
        entradas = _mensajes_con_folio(mensajes)
        self.assertEqual(len(entradas), 3)
        self.assertEqual([item[2] for item in entradas], [1, 2, 2])

    @patch(
        'model.microsoft_mail.obtener_configuraciones_folio',
        return_value=build_configuration(
            'IPN/CVDRD/{numero}/{ano}', 3, 'Arial', 10),
    )
    @patch('model.microsoft_mail._obtener_mensajes')
    def test_mantiene_estado_independiente_por_correo(
            self, obtener, _folio_config):
        obtener.return_value = [
            {'subject': 'IPN/CVDRD/050/2026', 'isRead': False,
             'receivedDateTime': '2026-11-09T12:00:00Z',
             'from': {'emailAddress': {'name': 'Ana', 'address': 'ana@example.com'}}},
            {'subject': 'IPN/CVDRD/050/2026', 'isRead': True,
             'receivedDateTime': '2026-11-09T13:00:00Z',
             'from': {'emailAddress': {'name': 'Luis', 'address': 'luis@example.com'}}},
        ]
        registros = obtener_correos_graph('usuario@outlook.com')
        self.assertEqual(len(registros), 2)
        self.assertEqual([r[8] for r in registros], ['Recibido', 'No leído'])
        self.assertEqual([r[11] for r in registros], ['2', '2'])
        self.assertEqual([r[13] for r in registros],
                         ['luis@example.com', 'ana@example.com'])
        obtener.assert_called_once_with('usuario@outlook.com')

    @patch('model.microsoft_mail.CONFIG')
    def test_buzon_propio_o_compartido(self, config):
        config.return_value = ''
        self.assertIn('/me/mailFolders/inbox/messages', _inbox_url())
        config.return_value = 'cvdr@escuela.edu.mx'
        self.assertIn('/users/cvdr%40escuela.edu.mx/mailFolders/inbox/messages',
                      _inbox_url())

    @patch(
        'model.microsoft_mail.obtener_configuraciones_folio',
        return_value=build_configuration(
            'IPN/CVDRD/{numero}/{ano}', 3, 'Arial', 10),
    )
    @patch('model.microsoft_mail._obtener_mensajes')
    def test_bandeja_completa_incluye_mensajes_sin_folio(
            self, obtener, _folio_config):
        obtener.return_value = [
            {'subject': 'IPN/CVDRD/050/2026', 'isRead': True},
            {'subject': 'Mensaje sin folio', 'isRead': False},
        ]

        filtrados = obtener_correos_graph('usuario@outlook.com')
        todos = obtener_correos_graph(
            'usuario@outlook.com', incluir_sin_folio=True)

        self.assertEqual(len(filtrados), 1)
        self.assertEqual(len(todos), 2)
        sin_folio = next(record for record in todos
                         if record[2] == 'Mensaje sin folio')
        self.assertEqual(sin_folio[0], '')
        self.assertEqual(sin_folio[8], 'No leído')

    def test_inbox_recognizes_active_and_historical_folio_formats(self):
        configurations = [
            build_configuration(
                'TEXTO-{ano}-{numero}-tEXTO', 3, 'Arial', 10),
            build_configuration(
                'IPN/CVDRD/{numero}/{ano}', 3, 'Arial', 10),
        ]
        messages = [
            {'subject': 'Oficio TEXTO-2026-070-tEXTO'},
            {'subject': 'Oficio IPN/CVDRD/071/2026'},
        ]

        entries = _mensajes_con_folio(messages, configurations)

        self.assertEqual(
            [entry[1] for entry in entries],
            ['TEXTO-2026-070-TEXTO', 'IPN/CVDRD/071/2026'],
        )

    @patch('model.microsoft_mail.CONFIG', return_value='buzon@escuela.edu.mx')
    @patch('model.microsoft_mail.obtener_token_graph', return_value='token')
    @patch('model.microsoft_mail.requests.patch')
    def test_abrir_correo_marca_leido_en_buzon_compartido(
            self, patch_graph, obtener_token, _config):
        patch_graph.return_value.ok = True

        marcar_correo_leido('usuario@outlook.com', 'id/123')

        patch_graph.assert_called_once()
        self.assertIn(
            '/users/buzon%40escuela.edu.mx/messages/id%2F123',
            patch_graph.call_args.args[0])
        self.assertEqual(patch_graph.call_args.kwargs['json'], {'isRead': True})
        obtener_token.assert_called_once_with('usuario@outlook.com')


if __name__ == '__main__':
    unittest.main()
