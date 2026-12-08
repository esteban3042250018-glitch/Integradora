import unittest
from unittest.mock import MagicMock, patch

from model.mail_access import usuario_puede_ver_correspondencia


class MailAccessTests(unittest.TestCase):
    @patch('model.mail_access.Database_connection')
    @patch('model.mail_access.database_cursor')
    def test_allowed_areas_grant_correspondence_access(
            self, database_cursor, database):
        cursor = MagicMock()
        database_cursor.return_value.__enter__.return_value = cursor
        cursor.fetchall.return_value = [
            ('Departamento de Servicios Administrativos y Técnicos',),
        ]

        self.assertTrue(
            usuario_puede_ver_correspondencia('USUARIO@EJEMPLO.ORG'))
        self.assertEqual(
            cursor.execute.call_args.args[1], ('usuario@ejemplo.org',))
        database.return_value.get_connection.return_value.close.assert_called_once()

    @patch('model.mail_access.Database_connection')
    @patch('model.mail_access.database_cursor')
    def test_unapproved_area_does_not_grant_correspondence_access(
            self, database_cursor, database):
        cursor = MagicMock()
        database_cursor.return_value.__enter__.return_value = cursor
        cursor.fetchall.return_value = [('Servicios Escolares',)]

        self.assertFalse(usuario_puede_ver_correspondencia('user@example.org'))
        database.return_value.get_connection.return_value.close.assert_called_once()

    @patch('model.mail_access.Database_connection')
    def test_empty_email_does_not_connect_to_database(self, database):
        self.assertFalse(usuario_puede_ver_correspondencia('  '))
        database.assert_not_called()


if __name__ == '__main__':
    unittest.main()
