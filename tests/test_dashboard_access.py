import unittest
from unittest.mock import patch

from model.oficios import listar_oficios_dashboard


class DashboardAccessTests(unittest.TestCase):
    @patch('model.oficios._db')
    @patch('model.oficios.usuario_puede_consultar_global', return_value=False)
    def test_dashboard_query_rejects_unconfigured_accounts(
        self, _permission, database,
    ):
        with self.assertRaises(PermissionError):
            listar_oficios_dashboard('area@example.org')

        database.assert_not_called()


if __name__ == '__main__':
    unittest.main()
