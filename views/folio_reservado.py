"""Segunda pantalla: visualización de folio reservado, antes del formulario."""
import sys
from pathlib import Path
from tkinter import messagebox
import customtkinter as ctk

RAIZ = Path(__file__).resolve().parent.parent  # carpeta "codigo"
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))
from views.ui_helpers import (
    Shell, ACCENT, BG, WHITE, LINE, TEXT, MUTED, PINK, GREEN, SOFT,
    label, card, button, open_screen, font,
)
from controller.database_connection import Database_connection
from model.document_store import obtener_documento
from controller.pdf_publication import publicar_pdf_oficio
from model.oficios import obtener_estado_oficio, oficio_ya_supero_creacion

class PantallaFolio(Shell):
    def __init__(self, master, folio):
        super().__init__(master, 'Crear documento')
        self.title('Gestión Institucional — Folio reservado')
        self.folio = folio
        if not self.usuario_id:
            messagebox.showerror(
                'Folio', 'No se encontró la cuenta autenticada.', parent=self)
            self.after(50, lambda: open_screen(self, 'home.py'))
            return
        try:
            borrador = Database_connection().obtener_borrador(
                folio, self.usuario_id, self.usuario_email)
        except (ConnectionError, PermissionError, RuntimeError, ValueError) as error:
            messagebox.showerror('Folio', str(error), parent=self)
            self.after(50, lambda: open_screen(self, 'home.py'))
            return
        if borrador is None:
            messagebox.showerror(
                'Folio',
                'Este folio no pertenece a tu cuenta ni a una de tus áreas.',
                parent=self,
            )
            self.after(50, lambda: open_screen(self, 'home.py'))
            return
        self.registro = obtener_documento(folio)
        if self.registro is None:
            messagebox.showerror('Folio', 'No se encontró el folio reservado.', parent=self)
            self.after(50, lambda: open_screen(self, 'home.py'))
            return

        contenido = ctk.CTkFrame(self.body, fg_color='transparent')
        contenido.pack(fill='x', padx=28, pady=24)
        button(contenido, '←  Volver', lambda: open_screen(self, 'home.py'), width=120).pack(anchor='w', pady=(0, 22))
        panel = card(contenido)
        panel.pack(fill='x', padx=55, pady=6)
        interior = ctk.CTkFrame(panel, fg_color='transparent')
        interior.pack(fill='x', padx=72, pady=32)
        sello = ctk.CTkFrame(interior, width=120, height=120, fg_color=PINK, corner_radius=60)
        sello.pack(pady=(0, 16))
        sello.pack_propagate(False)
        label(sello, '▤', 65, ACCENT).pack(expand=True)
        label(interior, 'Tu folio es:', 31, TEXT, True).pack(pady=(3, 14))
        folio_caja = ctk.CTkFrame(interior, fg_color='#F5E8EE', corner_radius=11)
        folio_caja.pack(fill='x', padx=85)
        label(folio_caja, folio, 24, ACCENT, True).pack(pady=22, padx=18)
        label(interior, 'Conserva este número para identificar tu documento.', 12, MUTED).pack(pady=(14, 28))
        self.btn_crear = button(interior, '▤  Crear documento', self.crear, primary=True,
                                height=62, fg_color=GREEN, hover_color='#18764F', font=font(19, True))
        self.btn_crear.pack(fill='x', padx=86, pady=(0, 14))
        self.btn_generar_pdf = button(
            interior, '↓  Generar PDF del Oficio', self.generar_pdf, height=58,
            text_color=ACCENT, border_color=ACCENT, font=font(17, True))
        self.btn_generar_pdf.pack(fill='x', padx=86)
        self.estado_folio = label(interior, '', 12, GREEN, True)
        self.estado_folio.pack(pady=(16, 0))
        self._actualizar_estado()

    def on_show(self):
        self._actualizar_estado()

    def _actualizar_estado(self):
        self.registro = obtener_documento(self.folio)
        if self.registro is None:
            return

        try:
            estado_actual = obtener_estado_oficio(self.folio)
        except Exception as error:
            self.estado_folio.configure(
                text=f'No se pudo verificar el estado en PostgreSQL: {error}',
                text_color=ACCENT,
            )
            self.btn_generar_pdf.configure(state='disabled')
            self.btn_crear.configure(state='disabled')
            return

        # Solo se bloquea la creación cuando el oficio ya pasó a una etapa
        # posterior. None es normal para un folio recién reservado.
        if oficio_ya_supero_creacion(estado_actual):
            self.estado_folio.configure(
                text=f'Este oficio ya avanzó al estado {estado_actual}. '
                     'No se puede regresar a la etapa de creación.',
                text_color=MUTED,
            )
            self.btn_crear.configure(text='✓  Documento creado', state='disabled')
            self.btn_generar_pdf.configure(state='disabled')
            return

        if estado_actual == 'Creado' and self.registro.get('estado') == 'Creado':
            self.estado_folio.configure(
                text='Documento guardado. Puedes generar su PDF o volver al inicio.',
                text_color=GREEN,
            )
            self.btn_crear.configure(text='✓  Documento creado', state='disabled')
            self.btn_generar_pdf.configure(state='normal')
            return

        # El folio sigue en la etapa inicial. Permite abrir el formulario.
        self.btn_crear.configure(text='▤  Crear documento', state='normal')
        self.btn_generar_pdf.configure(state='disabled')
        if estado_actual is None and self.registro.get('estado') == 'Creado':
            self.estado_folio.configure(
                text='El documento está guardado localmente. Abre el editor y vuelve '
                     'a guardarlo para completar su registro en PostgreSQL.',
                text_color=MUTED,
            )
        else:
            self.estado_folio.configure(
                text='Primero completa Asunto, Área emisora, Recepción y Cuerpo.',
                text_color=MUTED,
            )

    def navigate(self, name):
        if name == 'Crear documento':
            if self.registro.get('estado') != 'Creado':
                self.crear()
        else:
            super().navigate(name)

    def crear(self):
        open_screen(self, 'crear_documento.py', self.folio)

    def generar_pdf(self):
        try:
            registro = Database_connection().obtener_borrador(
                self.folio, self.usuario_id, self.usuario_email)
        except (ConnectionError, PermissionError, RuntimeError, ValueError) as error:
            messagebox.showerror('Generar PDF', str(error), parent=self)
            return
        if not registro or registro.get('estado') != 'Creado':
            messagebox.showwarning(
                'Generar PDF',
                'Solo se puede generar el PDF de un documento creado '
                'y disponible para tu área.',
                parent=self,
            )
            self.crear()
            return

        try:
            estado_actual = obtener_estado_oficio(self.folio)
        except Exception as error:
            messagebox.showerror('Generar PDF', str(error), parent=self)
            return
        if estado_actual != 'Creado':
            messagebox.showwarning(
                'Generar PDF',
                'Este oficio ya avanzó a una etapa posterior y no puede volver a creación.',
                parent=self,
            )
            self._actualizar_estado()
            return

        try:
            ruta_servidor = publicar_pdf_oficio(
                self.folio, registro, self.usuario_email)
        except (ConnectionError, RuntimeError, ValueError) as error:
            messagebox.showerror(
                'No se pudo publicar el PDF', str(error), parent=self)
            return

        messagebox.showinfo(
            'PDF publicado',
            f'El PDF ya está disponible en el servidor:\n{ruta_servidor}',
            parent=self,
        )
