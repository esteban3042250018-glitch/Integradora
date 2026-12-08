from datetime import date
import unittest
from unittest.mock import MagicMock, patch

from model.folio_format import (
    build_configuration_from_editor_segments,
    editor_segments_from_configuration,
    folio_number,
    folio_search_pattern,
    render_folio,
    reserve_next_folio,
)


class FolioFormatTests(unittest.TestCase):
    def test_editor_segments_keep_suffixes_and_word_font(self):
        segments = [
            {'tipo': 'texto', 'valor': 'IPN/CVDRD'},
            {'tipo': 'numero', 'valor': '/OF'},
            {'tipo': 'anio', 'valor': '/EXT'},
        ]

        configuration = build_configuration_from_editor_segments(
            segments, 3, 'Aptos Display', 11, 2026,
        )

        self.assertEqual(
            render_folio(7, configuration),
            'IPN-CVDRD-007OF-2026EXT',
        )
        self.assertEqual(configuration['fuente'], 'Aptos Display')
        self.assertEqual(
            editor_segments_from_configuration(configuration),
            [
                {'tipo': 'texto', 'valor': 'IPN'},
                {'tipo': 'texto', 'valor': 'CVDRD'},
                {'tipo': 'numero', 'valor': 'OF'},
                {'tipo': 'anio', 'valor': 'EXT'},
            ],
        )

    def test_search_and_number_parsing_accept_slash_separators(self):
        configuration = build_configuration_from_editor_segments(
            [
                {'tipo': 'texto', 'valor': 'IPN'},
                {'tipo': 'texto', 'valor': 'CVDRD'},
                {'tipo': 'numero', 'valor': ''},
                {'tipo': 'anio', 'valor': ''},
            ],
            3,
            'Arial',
            10,
        )

        pattern = folio_search_pattern(configuration)
        self.assertIsNotNone(pattern.search('Folio IPN/CVDRD/023/2026 recibido'))
        self.assertEqual(
            folio_number('IPN/CVDRD/023/2026', configuration, '2026'),
            23,
        )

    @patch('model.folio_format._folios_existentes')
    @patch('model.folio_format.read_configuration')
    def test_reservation_uses_database_counter_not_local_history_maximum(
            self, read_configuration, existing_folios):
        configuration = build_configuration_from_editor_segments(
            [
                {'tipo': 'texto', 'valor': 'IPN'},
                {'tipo': 'texto', 'valor': 'CVDRD'},
                {'tipo': 'numero', 'valor': ''},
                {'tipo': 'anio', 'valor': ''},
            ],
            3,
            'Arial',
            10,
        )
        read_configuration.return_value = configuration
        existing_folios.return_value = {
            f'IPN/CVDRD/083/{date.today().year}',
        }
        cursor = MagicMock()
        cursor.fetchone.return_value = (12,)

        folio = reserve_next_folio(cursor)

        self.assertEqual(folio, f'IPN-CVDRD-012-{date.today().year}')
        self.assertEqual(cursor.execute.call_args_list[-1].args[1], (13,))

    @patch('model.folio_format._folios_existentes')
    @patch('model.folio_format.read_configuration')
    def test_reservation_skips_existing_folio_at_counter_value(
            self, read_configuration, existing_folios):
        configuration = build_configuration_from_editor_segments(
            [
                {'tipo': 'texto', 'valor': 'IPN'},
                {'tipo': 'texto', 'valor': 'CVDRD'},
                {'tipo': 'numero', 'valor': ''},
                {'tipo': 'anio', 'valor': ''},
            ],
            3,
            'Arial',
            10,
        )
        read_configuration.return_value = configuration
        existing_folios.return_value = {
            f'IPN/CVDRD/012/{date.today().year}',
        }
        cursor = MagicMock()
        cursor.fetchone.return_value = (12,)

        folio = reserve_next_folio(cursor)

        self.assertEqual(folio, f'IPN-CVDRD-013-{date.today().year}')
        self.assertEqual(cursor.execute.call_args_list[-1].args[1], (14,))


if __name__ == '__main__':
    unittest.main()
