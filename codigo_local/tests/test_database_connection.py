import unittest
from unittest.mock import MagicMock, patch

import pg8000.dbapi as dbapi

from controller.database_connection import (
    Database_connection,
    _row_as_dict,
    database_cursor,
    database_transaction,
)


class DatabaseConnectionTests(unittest.TestCase):
    def test_row_as_dict_preserves_selected_column_names(self):
        cursor = MagicMock()
        cursor.description = [('folio',), ('estado',)]

        self.assertEqual(
            _row_as_dict(cursor, ('IPN/CVDRD/001/2026', 'Borrador')),
            {'folio': 'IPN/CVDRD/001/2026', 'estado': 'Borrador'},
        )
        self.assertIsNone(_row_as_dict(cursor, None))

    def test_database_cursor_closes_cursor_after_use(self):
        connection = MagicMock()
        cursor = connection.cursor.return_value

        with database_cursor(connection) as opened_cursor:
            self.assertIs(opened_cursor, cursor)

        cursor.close.assert_called_once()

    def test_database_transaction_commits_success_and_rolls_back_failure(self):
        connection = MagicMock()

        with database_transaction(connection):
            pass

        connection.commit.assert_called_once()
        connection.rollback.assert_not_called()

        connection.reset_mock()
        with self.assertRaisesRegex(ValueError, 'abort'):
            with database_transaction(connection):
                raise ValueError('abort')

        connection.rollback.assert_called_once()
        connection.commit.assert_not_called()

    def test_pdf_generation_does_not_notify_when_draft_is_missing(self):
        connection = MagicMock()
        cursor = connection.cursor.return_value
        cursor.fetchone.return_value = None

        with patch.object(
            Database_connection, 'get_connection', return_value=connection,
        ):
            with self.assertRaisesRegex(RuntimeError, 'No se encontró el borrador'):
                Database_connection().registrar_pdf_generado(
                    'folio-inexistente', 'C:/oficio.pdf')

        self.assertEqual(cursor.execute.call_count, 1)
        connection.rollback.assert_called_once()
        connection.commit.assert_not_called()
        connection.close.assert_called_once()

    def test_pdf_generation_updates_existing_office_route_without_draft_path(self):
        connection = MagicMock()
        cursor = connection.cursor.return_value
        cursor.fetchone.return_value = ('user-1', 'Usuario')

        with patch.object(
            Database_connection, 'get_connection', return_value=connection,
        ):
            Database_connection().registrar_pdf_generado(
                'IPN/001', 'C:/documentos/Oficio.pdf')

        statements = [call.args[0] for call in cursor.execute.call_args_list]
        draft_update = next(q for q in statements if 'UPDATE correspondencia.borradores' in q)
        office_update = next(q for q in statements if 'UPDATE correspondencia.oficios_envio' in q)
        self.assertNotIn('ruta_pdf_local', draft_update)
        self.assertIn('SET ruta = %s', office_update)
        connection.commit.assert_called_once()

    def test_pdf_route_update_targets_existing_office_row(self):
        connection = MagicMock()
        cursor = connection.cursor.return_value
        cursor.fetchone.return_value = ('IPN/001',)

        with patch.object(
            Database_connection, 'get_connection', return_value=connection,
        ):
            updated = Database_connection().actualizar_ruta_oficio(
                'IPN/001', 'C:/documentos/Oficio.pdf')

        self.assertTrue(updated)
        self.assertIn(
            'UPDATE correspondencia.oficios_envio',
            cursor.execute.call_args.args[0],
        )
        connection.commit.assert_called_once()
        connection.close.assert_called_once()

    def test_draft_lookup_reads_route_from_office_table(self):
        connection = MagicMock()
        cursor = connection.cursor.return_value
        database = Database_connection()

        with patch.object(database, 'get_connection', return_value=connection):
            database.obtener_borrador('IPN/001', 'user-1')

        query = cursor.execute.call_args.args[0]
        self.assertIn('b.recepcion', query)
        self.assertIn('o.ruta AS ruta_pdf', query)
        self.assertIn('LEFT JOIN correspondencia.oficios_envio', query)
        self.assertNotIn('ruta_pdf_local', query)

    def test_query_errors_are_reported_instead_of_returning_no_results(self):
        connection = MagicMock()
        cursor = connection.cursor.return_value
        cursor.execute.side_effect = dbapi.Error('database failure')

        with patch.object(
            Database_connection, 'get_connection', return_value=connection,
        ):
            with self.assertRaisesRegex(RuntimeError, 'ejecutar la consulta'):
                Database_connection().ejecutar_consulta('SELECT 1')

        connection.close.assert_called_once()


if __name__ == '__main__':
    unittest.main()
