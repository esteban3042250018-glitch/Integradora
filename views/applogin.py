import queue
import sys
import threading
from pathlib import Path
from tkinter import messagebox
import customtkinter as ctk
from PIL import Image, ImageDraw

VIEWS = Path(__file__).resolve().parent   # carpeta "views" (aquí vive ui_helpers.py)
RAIZ = VIEWS.parent                        # carpeta "codigo"
for ruta in (RAIZ, VIEWS):
    if str(ruta) not in sys.path:
        sys.path.insert(0, str(ruta))

from views.ui_helpers import *
from controller.app_paths import resource_path
from model.local_auth import autenticar_usuario_local


def _autenticar_local(nombre_usuario, password):
    try:
        return autenticar_usuario_local(nombre_usuario, password), None
    except (ConnectionError, OSError, RuntimeError, ValueError) as error:
        return None, error


class LoginApp(ctk.CTkFrame):
    def __init__(self, master):
        super().__init__(master, fg_color=BG, corner_radius=0)
        self.winfo_toplevel().title('01 — Acceso | Gestión Institucional')
        self.grid_columnconfigure(0, weight=41, uniform='panels')
        self.grid_columnconfigure(1, weight=59, uniform='panels')
        self.grid_rowconfigure(0, weight=1)

        self._auth_dialog = None
        self._auth_status_lbl = None
        self._auth_cancel_btn = None
        self._cancel_event = None

        left = ctk.CTkFrame(self, fg_color=WINE, corner_radius=0)
        left.grid(row=0, column=0, sticky='nsew')
        left.grid_columnconfigure(0, weight=1)
        left.grid_rowconfigure(0, weight=1)
        left.grid_rowconfigure(7, weight=1)

        right = ctk.CTkFrame(self, fg_color=BG, corner_radius=0)
        right.grid(row=0, column=1, sticky='nsew')

        content = ctk.CTkFrame(left, fg_color='transparent')
        content.grid(row=0, column=0, sticky='nsew', padx=42, pady=38)
        content.grid_columnconfigure(0, weight=1)

        logo = ctk.CTkFrame(
            content, width=120, height=120, fg_color='transparent',
            corner_radius=0,
        )
        logo.grid(row=0, column=0, sticky='w', pady=(0, 24))
        logo.grid_propagate(False)

        try:
            with Image.open(resource_path('views', 'assets', 'cvdr.jpg')) as source:
                original = source.convert('RGBA')
            width, height = original.size
            side = max(width, height)
            canvas = Image.new('RGBA', (side, side), (255, 255, 255, 255))
            canvas.paste(
                original, ((side - width) // 2, (side - height) // 2),
                mask=original,
            )
            canvas = canvas.resize((120, 120), Image.Resampling.LANCZOS)
            mask = Image.new('L', (120, 120), 0)
            ImageDraw.Draw(mask).ellipse((0, 0, 119, 119), fill=255)
            canvas.putalpha(mask)
            self.logo_image = ctk.CTkImage(
                light_image=canvas, dark_image=canvas, size=(120, 120))
            ctk.CTkLabel(
                logo, image=self.logo_image, text='', fg_color='transparent',
            ).place(relx=.5, rely=.5, anchor='center')
        except OSError:
            label(
                logo, 'CVDR', 30, WHITE, True,
            ).place(relx=.5, rely=.5, anchor='center')

        label(
            content,
            'CENTRO DE VINCULACIÓN Y DESARROLLO\nREGIONAL',
            20, WHITE, True, justify='left', anchor='w',
        ).grid(row=1, column=0, sticky='w')
        label(
            content,
            'Una plataforma centralizada para facilitar la administración, '
            'organización y seguimiento de los procesos institucionales.',
            16, '#E8DCE1', wraplength=470, justify='left', anchor='w',
        ).grid(row=2, column=0, sticky='w', pady=(16, 0))

        ctk.CTkFrame(
            content, width=72, height=3, corner_radius=2, fg_color='#C58A9E',
        ).grid(row=3, column=0, sticky='w', pady=(24, 22))

        for index, text in enumerate((
            'Acceso organizado a las herramientas',
            'Información centralizada',
            'Interfaz sencilla y consistente',
        )):
            item = ctk.CTkFrame(content, fg_color='transparent')
            item.grid(row=4 + index, column=0, sticky='w', pady=5)
            label(item, '✓', 17, WHITE, True, width=30).pack(side='left')
            label(item, text, 14, '#F2E9ED', anchor='w').pack(side='left')

        label(
            content, 'PLATAFORMA ADMINISTRATIVA',
            11, '#CBAAB7', True, anchor='w',
        ).grid(row=8, column=0, sticky='sw', pady=(28, 0))

        form = ctk.CTkFrame(right, fg_color='transparent', width=680)
        form.place(relx=.5, rely=.5, anchor='center')
        form.grid_columnconfigure(0, weight=1, minsize=680)

        label(form, 'Bienvenido', 40, TEXT, True, anchor='w').grid(
            row=0, column=0, sticky='ew')
        label(
            form, 'Iniciar sesión', 16, MUTED, anchor='w',
        ).grid(row=1, column=0, sticky='ew', pady=(8, 30))

        form_card = card(form, width=520)
        form_card.grid(row=2, column=0, sticky='ew')
        form_card.grid_columnconfigure(0, weight=1)
        button_area = ctk.CTkFrame(form_card, fg_color='transparent')
        button_area.pack(fill='both', expand=True, padx=12, pady=24)
        button_area.grid_columnconfigure(0, weight=1)

        label(button_area, 'Cuenta local', 12, MUTED, True).grid(
            row=0, column=0, sticky='w', pady=(0, 8))
        self.usuario_local_entry = entry(
            button_area, 'Usuario (correo institucional)', height=46,
        )
        self.usuario_local_entry.grid(row=1, column=0, sticky='ew', pady=(0, 10))
        self.password_local_entry = entry(
            button_area, 'Contraseña', height=46, show='*',
        )
        self.password_local_entry.grid(row=2, column=0, sticky='ew', pady=(0, 12))
        self.password_local_entry.bind(
            '<Return>', lambda _event: self.iniciar_sesion_local(),
        )
        self.btn_local = button(
            button_area, 'Iniciar sesión',
            self.iniciar_sesion_local, height=48,
        )
        self.btn_local.grid(row=3, column=0, sticky='ew')

    # ---------------------------------------------------------
    # DIÁLOGO DE ESPERA Y FLUJO DE AUTENTICACIÓN
    # ---------------------------------------------------------
    def _abrir_dialogo_espera(self, mensaje='Validando el acceso local…'):
        self._cerrar_dialogo_espera()
        root = self.winfo_toplevel()

        dlg = ctk.CTkToplevel(root)
        dlg.title('Inicio de sesión')
        dlg.configure(fg_color=BG)
        dlg.resizable(False, False)
        dlg.transient(root)
        dlg.grab_set()
        dlg.protocol('WM_DELETE_WINDOW', self._cancelar_autenticacion)

        ancho, alto = 380, 175
        root.update_idletasks()
        x = root.winfo_rootx() + (root.winfo_width() - ancho) // 2
        y = root.winfo_rooty() + (root.winfo_height() - alto) // 2
        dlg.geometry(f'{ancho}x{alto}+{max(x, 0)}+{max(y, 0)}')

        contenedor = card(dlg)
        contenedor.pack(fill='both', expand=True, padx=16, pady=16)

        self._auth_status_lbl = label(
            contenedor,
            mensaje,
            15, TEXT, True, wraplength=320, justify='center',
        )
        self._auth_status_lbl.pack(expand=True, pady=(18, 10), padx=16)

        self._auth_cancel_btn = button(
            contenedor,
            'Cancelar',
            self._cancelar_autenticacion,
            primary=False,
            height=36,
            width=130,
        )
        self._auth_cancel_btn.pack(pady=(0, 16))

        self._auth_dialog = dlg

    def _cerrar_dialogo_espera(self):
        if self._auth_dialog is not None and self._auth_dialog.winfo_exists():
            try:
                self._auth_dialog.grab_release()
            except Exception:
                pass
            self._auth_dialog.destroy()
        self._auth_dialog = None
        self._auth_status_lbl = None
        self._auth_cancel_btn = None

    def _cancelar_autenticacion(self):
        if self._cancel_event is not None:
            self._cancel_event.set()
        self._cerrar_dialogo_espera()
        self._restaurar_botones_login()

    def _restaurar_botones_login(self):
        self.btn_local.configure(state='normal', text='Iniciar sesión')

    def limpiar_campos(self):
        self.usuario_local_entry.delete(0, 'end')
        self.password_local_entry.delete(0, 'end')
        self.password_local_entry.configure(show='*')
        self._restaurar_botones_login()

    def iniciar_sesion_local(self):
        nombre_usuario = self.usuario_local_entry.get().strip()
        password = self.password_local_entry.get()
        if not nombre_usuario or not password:
            messagebox.showerror(
                'Acceso local', 'Escribe tu correo y contraseña.', parent=self,
            )
            return

        self.btn_local.configure(state='disabled', text='Validando...')
        self._cancel_event = threading.Event()
        self._abrir_dialogo_espera('Validando el acceso local…')
        cancel_event = self._cancel_event
        outcomes = queue.Queue()

        def background_task():
            outcomes.put(_autenticar_local(nombre_usuario, password))

        threading.Thread(target=background_task, daemon=True).start()
        self.after(
            100, self._comprobar_autenticacion_local, outcomes, cancel_event,
        )

    def _comprobar_autenticacion_local(self, outcomes, cancel_event):
        if cancel_event.is_set():
            return
        try:
            usuario, error = outcomes.get_nowait()
        except queue.Empty:
            self.after(
                100, self._comprobar_autenticacion_local,
                outcomes, cancel_event,
            )
            return

        if cancel_event.is_set():
            return
        self._cerrar_dialogo_espera()
        self._restaurar_botones_login()
        self.password_local_entry.delete(0, 'end')
        if error is not None:
            messagebox.showerror(
                'Acceso local', str(error), parent=self,
            )
            return
        if usuario is None:
            messagebox.showerror(
                'Acceso local',
                'Usuario o contraseña incorrectos, o la cuenta no tiene un área activa.',
                parent=self,
            )
            return

        correo = usuario['correo']
        nombre = correo.split('@', 1)[0]
        open_screen(
            self, 'home.py',
            extra_args=[
                nombre, f"local:{usuario['id_empleado']}", correo,
            ],
        )