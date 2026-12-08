import unittest
from unittest.mock import MagicMock, patch

import pg8000.dbapi as dbapi

from model.areas_usuarios import (
    agregar_area,
    establecer_permiso_administracion_area,
    listar_areas_administracion,
    listar_areas_usuario,
    usuario_puede_administrar,
    usuario_puede_consultar_global,
)


class AreaPermissionTests(unittest.TestCase):
    def setUp(self):
        self.connection = MagicMock()
        self.cursor = MagicMock()
        self.context = MagicMock()
        self.context.__enter__.return_value = self.cursor

    @patch('model.areas_usuarios.database_cursor')
    @patch('model.areas_usuarios.Database_connection')
    def test_admin_permission_uses_active_area_flag(
        self, database_connection, database_cursor,
    ):
        self.cursor.fetchone.return_value = (True,)
        database_connection.return_value.get_connection.return_value = (
            self.connection
        )
        database_cursor.return_value = self.context

        self.assertTrue(usuario_puede_administrar(' Admin@Example.org '))

        query, parameters = self.cursor.execute.call_args.args
        self.assertIn('a.puede_administrar = TRUE', query)
        self.assertEqual(parameters, ('admin@example.org',))
        self.connection.close.assert_called_once_with()

    @patch('model.areas_usuarios.config', return_value='global@example.org')
    def test_global_consultation_permission_matches_configured_email(
        self, read_setting,
    ):
        self.assertTrue(
            usuario_puede_consultar_global(' Global@Example.org ')
        )
        self.assertFalse(
            usuario_puede_consultar_global('other@example.org')
        )
        read_setting.assert_called_with(
            'GI_CONSULTA_GLOBAL_EMAIL', default='',
        )

    @patch('model.areas_usuarios.config', return_value='')
    def test_global_consultation_is_disabled_without_configured_email(
        self, _read_setting,
    ):
        self.assertFalse(
            usuario_puede_consultar_global('persona@example.org')
        )

    @patch('model.areas_usuarios.database_cursor')
    @patch('model.areas_usuarios.Database_connection')
    def test_user_area_list_is_limited_to_active_assignments(
        self, database_connection, database_cursor,
    ):
        self.cursor.fetchall.return_value = [(7, 'Área autorizada')]
        database_connection.return_value.get_connection.return_value = (
            self.connection
        )
        database_cursor.return_value = self.context

        self.assertEqual(
            listar_areas_usuario(' Persona@Example.org '),
            [(7, 'Área autorizada')],
        )
        query, parameters = self.cursor.execute.call_args.args
        self.assertIn('ae.activo = TRUE', query)
        self.assertIn('e.activo = TRUE', query)
        self.assertEqual(parameters, ('persona@example.org',))
        self.connection.close.assert_called_once_with()

    @patch('model.areas_usuarios.database_cursor')
    @patch('model.areas_usuarios.Database_connection')
    def test_permission_query_failure_is_reported(
        self, database_connection, database_cursor,
    ):
        self.cursor.execute.side_effect = dbapi.DatabaseError('query failed')
        database_connection.return_value.get_connection.return_value = (
            self.connection
        )
        database_cursor.return_value = self.context

        with self.assertRaisesRegex(
            RuntimeError, 'No se pudo validar.*query failed',
        ):
            usuario_puede_administrar('admin@example.org')

        self.connection.close.assert_called_once_with()

    @patch('model.areas_usuarios.database_cursor')
    @patch('model.areas_usuarios.Database_connection')
    def test_area_list_includes_administration_flag(
        self, database_connection, database_cursor,
    ):
        self.cursor.fetchall.return_value = [(7, 'Área autorizada', True)]
        database_connection.return_value.get_connection.return_value = (
            self.connection
        )
        database_cursor.return_value = self.context

        self.assertEqual(
            listar_areas_administracion(),
            [(7, 'Área autorizada', True)],
        )
        self.assertIn(
            'SELECT id_area, nombre, puede_administrar',
            self.cursor.execute.call_args.args[0],
        )
        self.connection.close.assert_called_once_with()

    @patch('model.areas_usuarios.database_transaction')
    @patch('model.areas_usuarios.database_cursor')
    @patch('model.areas_usuarios.Database_connection')
    def test_new_area_can_enable_administration(
        self, database_connection, database_cursor, transaction,
    ):
        self.cursor.fetchone.return_value = (42,)
        database_connection.return_value.get_connection.return_value = (
            self.connection
        )
        database_cursor.return_value = self.context

        self.assertEqual(
            agregar_area('Área administrativa', puede_administrar=True), 42,
        )

        query, parameters = self.cursor.execute.call_args.args
        self.assertIn('puede_administrar', query)
        self.assertEqual(parameters, ('Área administrativa', True))
        transaction.assert_called_once_with(self.connection)

    @patch('model.areas_usuarios.database_transaction')
    @patch('model.areas_usuarios.database_cursor')
    @patch('model.areas_usuarios.Database_connection')
    def test_area_administration_flag_can_be_changed(
        self, database_connection, database_cursor, transaction,
    ):
        self.cursor.rowcount = 1
        database_connection.return_value.get_connection.return_value = (
            self.connection
        )
        database_cursor.return_value = self.context

        establecer_permiso_administracion_area(7, True)

        query, parameters = self.cursor.execute.call_args.args
        self.assertIn('SET puede_administrar = %s', query)
        self.assertEqual(parameters, (True, 7))
        transaction.assert_called_once_with(self.connection)


if __name__ == '__main__':
    unittest.main()
