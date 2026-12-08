import unittest
from unittest.mock import MagicMock, patch

from model.local_auth import (
    PASSWORD_MIN_LENGTH,
    _password_hash,
    autenticar_usuario_local,
    guardar_credencial_local,
)


class LocalAuthenticationTests(unittest.TestCase):
    def _database_cursor(self, cursor):
        context = MagicMock()
        context.__enter__.return_value = cursor
        return context

    def test_authentication_uses_employee_email_and_password_hash(self):
        salt = b'0123456789abcdef'
        cursor = MagicMock()
        cursor.fetchone.return_value = (
            7, 'persona@example.org', salt,
            _password_hash('una contraseña suficientemente larga', salt),
        )
        connection = MagicMock()

        with (
            patch('model.local_auth.Database_connection') as database,
            patch(
                'model.local_auth.database_cursor',
                return_value=self._database_cursor(cursor),
            ),
        ):
            database.return_value.get_connection.return_value = connection
            result = autenticar_usuario_local(
                ' PERSONA@EXAMPLE.ORG ',
                'una contraseña suficientemente larga',
            )

        self.assertEqual(
            result,
            {'id_empleado': 7, 'correo': 'persona@example.org'},
        )
        query, parameters = cursor.execute.call_args.args
        self.assertIn('correspondencia.credenciales_locales', query)
        self.assertIn('correspondencia.area_empleado', query)
        self.assertIn('e.activo = TRUE', query)
        self.assertEqual(parameters, ('persona@example.org',))
        connection.close.assert_called_once_with()

    def test_wrong_password_does_not_authenticate(self):
        salt = b'0123456789abcdef'
        cursor = MagicMock()
        cursor.fetchone.return_value = (
            7, 'persona@example.org', salt,
            _password_hash('password correcto', salt),
        )
        connection = MagicMock()

        with (
            patch('model.local_auth.Database_connection') as database,
            patch(
                'model.local_auth.database_cursor',
                return_value=self._database_cursor(cursor),
            ),
        ):
            database.return_value.get_connection.return_value = connection
            result = autenticar_usuario_local(
                'persona@example.org', 'password incorrecto')

        self.assertIsNone(result)

    def test_password_policy_is_enforced_before_database_access(self):
        with patch('model.local_auth.Database_connection') as database:
            with self.assertRaisesRegex(
                ValueError, str(PASSWORD_MIN_LENGTH),
            ):
                guardar_credencial_local(7, 'short')

        database.assert_not_called()

    def test_saved_password_is_salted_and_never_stored_as_plaintext(self):
        cursor = MagicMock()
        cursor.fetchone.return_value = (7,)
        connection = MagicMock()

        with (
            patch('model.local_auth.Database_connection') as database,
            patch(
                'model.local_auth.database_cursor',
                return_value=self._database_cursor(cursor),
            ),
            patch('model.local_auth.database_transaction') as transaction,
        ):
            database.return_value.get_connection.return_value = connection
            guardar_credencial_local(7, 'password de prueba segura')

        self.assertEqual(cursor.execute.call_count, 2)
        query, parameters = cursor.execute.call_args.args
        self.assertIn('INSERT INTO correspondencia.credenciales_locales', query)
        self.assertEqual(parameters[0], 7)
        self.assertEqual(len(parameters[1]), 16)
        self.assertEqual(len(parameters[2]), 32)
        self.assertNotEqual(parameters[2], b'password de prueba segura')
        transaction.assert_called_once_with(connection)
        connection.close.assert_called_once_with()


if __name__ == '__main__':
    unittest.main()
