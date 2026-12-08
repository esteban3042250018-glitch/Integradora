import unittest
from unittest.mock import MagicMock, patch

from controller.database_connection import Database_connection


class DatabasePdfStorageTests(unittest.TestCase):
    def test_pdf_publication_persists_server_path_and_notifies_owner(self):
        connection = MagicMock()
        cursor = connection.cursor.return_value
        cursor.rowcount = 1
        cursor.fetchone.return_value = ('user-1', 'Usuario')

        with patch.object(
            Database_connection, 'get_connection', return_value=connection,
        ):
            Database_connection().registrar_pdf_generado(
                'IPN/123',
                'Asunto',
                '/srv/oficios/Oficio_123.pdf',
                'usuario@example.org',
            )

        consultas = cursor.execute.call_args_list
        self.assertIn(
            'UPDATE correspondencia.oficios_envio',
            consultas[0].args[0],
        )
        self.assertEqual(
            consultas[0].args[1],
            ('Asunto', '/srv/oficios/Oficio_123.pdf', 'IPN/123'),
        )
        self.assertIn(
            'UPDATE correspondencia.borradores',
            consultas[1].args[0],
        )
        self.assertEqual(
            consultas[1].args[1],
            ('IPN/123', 'usuario@example.org'),
        )
        self.assertIn('area_empleado', consultas[1].args[0])
        self.assertIn(
            'INSERT INTO correspondencia.notificaciones',
            consultas[2].args[0],
        )
        connection.commit.assert_called_once()
        connection.rollback.assert_not_called()
        connection.close.assert_called_once()

    def test_missing_postgres_host_does_not_fall_back_to_localhost(self):
        with patch(
            'controller.database_connection.DB_config',
            {'host': '', 'port': 5432, 'database': 'postgres'},
        ), patch(
            'controller.database_connection.dbapi.connect',
        ) as connect:
            with self.assertRaisesRegex(ConnectionError, 'POSTGRES_HOST'):
                Database_connection().get_connection()

        connect.assert_not_called()


if __name__ == '__main__':
    unittest.main()
