import unittest
from unittest.mock import MagicMock, patch

from controller.database_connection import Database_connection


class DraftAreaAccessTests(unittest.TestCase):
    def setUp(self):
        self.connection = MagicMock()
        self.cursor = MagicMock()
        self.cursor_context = MagicMock()
        self.cursor_context.__enter__.return_value = self.cursor

    @patch('controller.database_connection.database_cursor')
    @patch('controller.database_connection.Database_connection.get_connection')
    def test_area_members_can_list_assigned_drafts(
        self, get_connection, database_cursor,
    ):
        get_connection.return_value = self.connection
        database_cursor.return_value = self.cursor_context
        self.cursor.fetchall.return_value = []

        Database_connection().listar_borradores(
            'creator-id', 'member@example.org')

        query, parameters = self.cursor.execute.call_args.args
        self.assertIn('correspondencia.area_empleado', query)
        self.assertIn('d.area_emisora', query)
        self.assertIn('LOWER(BTRIM(em.correo))', query)
        self.assertEqual(parameters, ('creator-id', 'member@example.org'))

    @patch('controller.database_connection.Database_connection.get_connection')
    def test_saving_draft_requires_membership_in_its_area(
        self, get_connection,
    ):
        get_connection.return_value = self.connection
        self.cursor.rowcount = 1

        with patch(
            'controller.database_connection.database_cursor',
            return_value=self.cursor_context,
        ):
            Database_connection().guardar_borrador(
                'IPN/123', 'creator-id', 'Asunto', 'Dirección', 'Recepción',
                '<p>Texto</p>', 'member@example.org',
            )

        query, parameters = self.cursor.execute.call_args.args
        self.assertIn('UPDATE correspondencia.borradores d', query)
        self.assertIn('d.usuario_id = %s', query)
        self.assertIn('correspondencia.area_empleado', query)
        self.assertEqual(query.count('%s'), len(parameters))
        self.assertEqual(parameters[-1], 'member@example.org')
        self.connection.commit.assert_called_once_with()

    @patch('controller.database_connection.database_cursor')
    @patch('controller.database_connection.Database_connection.get_connection')
    @patch('model.folio_format.reserve_next_folio', return_value='IPN/124')
    def test_folio_reservation_broadcasts_notification_in_same_transaction(
        self, _reserve_next_folio, get_connection, database_cursor,
    ):
        get_connection.return_value = self.connection
        database_cursor.return_value = self.cursor_context

        folio = Database_connection().reservar_borrador(
            'creator-id', 'Creador')

        self.assertEqual(folio, 'IPN/124')
        queries = [
            call.args[0]
            for call in self.cursor.execute.call_args_list
        ]
        self.assertIn(
            'INSERT INTO correspondencia.borradores', queries[1])
        self.assertIn(
            'INSERT INTO correspondencia.notificaciones', queries[2])
        self.assertIn("'folio_en_uso'", queries[2])
        self.assertEqual(
            self.cursor.execute.call_args_list[2].args[1],
            (
                'IPN/124',
                'El oficio N.º IPN/124 ya está en uso.',
                'creator-id',
            ),
        )
        self.connection.commit.assert_called_once_with()


if __name__ == '__main__':
    unittest.main()
