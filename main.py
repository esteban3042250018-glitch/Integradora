import os
import sys
from tkinter import messagebox

import customtkinter as ctk

from model.areas_usuarios import (
    usuario_puede_administrar,
    usuario_puede_consultar_global,
)
from views.applogin import LoginApp
from views.ui_helpers import BG, maximize_window, window_setup

LOCAL_ALLOWED_SCREENS = {
    'applogin.py',
    'home.py',
    'enviados.py',
    'reportes.py',
    'folio_reservado.py',
    'crear_documento.py',
}

LOCAL_ADMIN_SCREENS = {
    'areas_usuarios.py',
    'update.py',
}


def puede_abrir_pantalla(filename, correo=None):
    if filename == 'dashboard.py':
        return usuario_puede_consultar_global(correo)
    if filename in LOCAL_ALLOWED_SCREENS:
        return True
    return (
        filename in LOCAL_ADMIN_SCREENS
        and usuario_puede_administrar(correo)
    )


class GestionInstitucionalApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        window_setup(self, 'Gestión Institucional - Control Documental')
        self.protocol('WM_DELETE_WINDOW', self.close)

        self.page_host = ctk.CTkFrame(self, fg_color=BG, corner_radius=0)
        self.page_host.pack(fill='both', expand=True)
        self.pages = {}
        self.login = LoginApp(self.page_host)
        self.login.place(relx=0, rely=0, relwidth=1, relheight=1)
        self.active_page = self.login

    def show_screen(self, filename, extra_args=None):
        self.after_idle(lambda: maximize_window(self))
        extra_args = extra_args or []
        if isinstance(extra_args, (str, int)):
            extra_args = [str(extra_args)]

        try:
            permitido = puede_abrir_pantalla(
                filename,
                os.environ.get('GI_USUARIO_EMAIL', ''),
            )
        except (ConnectionError, RuntimeError, ValueError) as error:
            messagebox.showerror(
                'Permisos',
                f'No se pudo validar el acceso a esta pantalla:\n\n{error}',
                parent=self,
            )
            return
        if not permitido:
            messagebox.showerror(
                'Acceso restringido',
                'Tu cuenta no tiene permiso para abrir esta pantalla.',
                parent=self,
            )
            return

        if filename in {'home.py', 'enviados.py'} and extra_args:
            os.environ['GI_USUARIO'] = str(extra_args[0])
            if len(extra_args) > 1:
                os.environ['GI_USUARIO_ID'] = str(extra_args[1])
            if len(extra_args) > 2:
                os.environ['GI_USUARIO_EMAIL'] = str(extra_args[2])

        if filename == 'applogin.py':
            for name in (
                'GI_USUARIO', 'GI_USUARIO_ID', 'GI_USUARIO_EMAIL',
            ):
                os.environ.pop(name, None)
            self.login.limpiar_campos()
            if self.active_page is not self.login:
                self.active_page.place_forget()
                self.active_page = self.login
                self.login.place(relx=0, rely=0, relwidth=1, relheight=1)
                self.title('01 — Acceso | Gestión Institucional')
            return

        constructors = {
            'home.py': self._home,
            'folio_reservado.py': self._folio,
            'crear_documento.py': self._crear_documento,
            'enviados.py': self._enviados,
            'dashboard.py': self._dashboard,
            'reportes.py': self._reportes,
            'update.py': self._actualizacion,
            'areas_usuarios.py': self._areas_usuarios,
        }
        constructor = constructors.get(filename)
        if constructor is None:
            messagebox.showerror('Navegación', f'Pantalla no reconocida: {filename}', parent=self)
            return

        if filename == 'home.py':
            key_args = tuple(extra_args[1:]) if len(extra_args) > 1 else ()
        elif filename in {'folio_reservado.py', 'crear_documento.py'}:
            key_args = tuple(extra_args)
        else:
            key_args = ()
        key = (filename, key_args)
        page = self.pages.get(key)
        if page is self.active_page:
            return

        if page is None:
            try:
                page = constructor(extra_args)
            except (
                ImportError, OSError, RuntimeError, ValueError,
                PermissionError,
            ) as error:
                messagebox.showerror('Navegación', str(error), parent=self)
                return
            page.place(relx=0, rely=0, relwidth=1, relheight=1)
            self.pages[key] = page

        self.active_page.place_forget()
        self.active_page = page
        page.place(relx=0, rely=0, relwidth=1, relheight=1)
        page.lift()
        on_show = getattr(page, 'on_show', None)
        if on_show is not None:
            on_show()

    def _folio(self, args):
        from views.folio_reservado import PantallaFolio
        if not args:
            raise ValueError('Falta el folio reservado.')
        return PantallaFolio(self.page_host, str(args[0]))

    def _crear_documento(self, args):
        from views.crear_documento import CrearDocumentoApp
        if not args:
            raise ValueError('Falta el folio del documento.')
        return CrearDocumentoApp(self.page_host, str(args[0]))

    def _enviados(self, _args):
        from views.enviados import EnviadosApp
        return EnviadosApp(self.page_host)

    def _dashboard(self, _args):
        from views.dashboard import DashboardOficiosApp
        return DashboardOficiosApp(self.page_host)

    def _reportes(self, _args):
        from views.reportes import ReportesApp
        return ReportesApp(self.page_host)

    def _actualizacion(self, _args):
        from views.update import DashboardApp
        return DashboardApp(self.page_host)

    def _areas_usuarios(self, _args):
        from views.areas_usuarios import AreasUsuariosApp
        return AreasUsuariosApp(self.page_host)

    def _home(self, _args):
        from views.home import AppGestiónInstitucional
        return AppGestiónInstitucional(self.page_host)

    def _confirmar_cierre(self):
        for page in self.pages.values():
            guardar_borrador = getattr(page, 'guardar_borrador_pendiente', None)
            if guardar_borrador is not None and not guardar_borrador():
                messagebox.showerror(
                    'Borrador sin guardar',
                    'No se pudo respaldar un borrador en PostgreSQL. '
                    'La aplicación permanecerá abierta para que puedas reintentar.',
                    parent=self,
                )
                return False
        dirty_pages = [
            page for page in self.pages.values() if getattr(page, 'unsaved', False)
        ]
        if dirty_pages and not messagebox.askyesno(
            'Cambios sin guardar',
            '¿Cerrar sin guardar los cambios?',
            parent=self,
        ):
            return False
        return True

    def cerrar_sesion(self):
        if not self._confirmar_cierre():
            return
        pages = tuple(self.pages.values())
        self.show_screen('applogin.py')
        for page in pages:
            page.destroy()
        self.pages.clear()

    def close(self):
        if not self._confirmar_cierre():
            return
        self.destroy()


def main():
    if len(sys.argv) > 1:
        messagebox.showerror('Inicio', 'No se admiten argumentos de pantalla.')
        return
    GestionInstitucionalApp().mainloop()


if __name__ == '__main__':
    main()
