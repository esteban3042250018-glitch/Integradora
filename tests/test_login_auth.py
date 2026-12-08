import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from main import GestionInstitucionalApp, puede_abrir_pantalla
from views.applogin import LoginApp, _autenticar_local
from views.ui_helpers import Shell


class LoginAuthenticationTests(unittest.TestCase):
    def test_local_login_uses_local_credentials(self):
        account = {'id_empleado': 7, 'correo': 'persona@example.org'}
        with patch(
                'views.applogin.autenticar_usuario_local',
                return_value=account) as local_auth:
            result, error = _autenticar_local(
                'persona@example.org', 'password local')

        self.assertIs(result, account)
        self.assertIsNone(error)
        local_auth.assert_called_once_with(
            'persona@example.org', 'password local')

    def test_local_session_admin_access_follows_assigned_area_permission(self):
        with patch(
            'main.usuario_puede_administrar', return_value=False,
        ), patch(
            'main.usuario_puede_consultar_global', return_value=False,
        ):
            self.assertTrue(puede_abrir_pantalla('home.py'))
            self.assertFalse(puede_abrir_pantalla('dashboard.py'))
            self.assertFalse(puede_abrir_pantalla(
                'areas_usuarios.py', 'persona@example.org'))
            self.assertFalse(puede_abrir_pantalla(
                'update.py', 'persona@example.org'))
            self.assertTrue(puede_abrir_pantalla(
                'enviados.py', 'persona@example.org'))

        with patch(
            'main.usuario_puede_consultar_global', return_value=True,
        ):
            self.assertTrue(puede_abrir_pantalla(
                'dashboard.py', 'global@example.org'))

        with patch('main.usuario_puede_administrar', return_value=True) as check:
            self.assertTrue(puede_abrir_pantalla(
                'areas_usuarios.py', 'admin@example.org'))
            self.assertTrue(puede_abrir_pantalla(
                'update.py', 'admin@example.org'))
        self.assertEqual(check.call_count, 2)

    def test_local_administrator_can_navigate_to_admin_screens(self):
        app = SimpleNamespace(
            puede_ver_correspondencia=False,
            puede_administrar=True,
            puede_consultar_global=False,
        )
        with patch('views.ui_helpers.open_screen') as open_screen:
            Shell.navigate(app, 'Configuración')
            Shell.navigate(app, 'Áreas y usuarios')

        self.assertEqual(
            [call.args[1] for call in open_screen.call_args_list],
            ['update.py', 'areas_usuarios.py'],
        )

    def test_dashboard_can_return_to_correspondence_without_mail_filter(self):
        app = SimpleNamespace(
            puede_ver_correspondencia=True,
            puede_administrar=False,
            puede_consultar_global=False,
        )
        with patch('views.ui_helpers.open_screen') as open_screen:
            Shell.navigate(app, 'Correspondencia')

        open_screen.assert_called_once_with(app, 'home.py')

    def test_generate_oficio_from_other_page_returns_to_home(self):
        app = SimpleNamespace(
            puede_ver_correspondencia=False,
            puede_administrar=False,
            puede_consultar_global=False,
        )
        with patch('views.ui_helpers.open_screen') as open_screen:
            Shell.navigate(app, 'Generar oficio')

        open_screen.assert_called_once_with(app, 'home.py')

    def test_logout_clears_and_masks_local_password(self):
        username = Mock()
        password = Mock()
        app = SimpleNamespace(
            usuario_local_entry=username,
            password_local_entry=password,
            _restaurar_botones_login=Mock(),
        )

        LoginApp.limpiar_campos(app)

        username.delete.assert_called_once_with(0, 'end')
        password.delete.assert_called_once_with(0, 'end')
        password.configure.assert_called_once_with(show='*')
        app._restaurar_botones_login.assert_called_once_with()

    def test_logout_returns_to_login_and_destroys_cached_views(self):
        page = Mock()
        pages = {'home': page}
        app = SimpleNamespace(
            pages=pages,
            _confirmar_cierre=lambda: True,
            show_screen=Mock(),
        )

        GestionInstitucionalApp.cerrar_sesion(app)

        app.show_screen.assert_called_once_with('applogin.py')
        page.destroy.assert_called_once()
        self.assertEqual(pages, {})


if __name__ == '__main__':
    unittest.main()
