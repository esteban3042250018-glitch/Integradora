import os
import sys
import tempfile
import threading
import time
from datetime import date
from pathlib import Path

current_dir = Path(__file__).resolve().parent
root_dir = current_dir.parent
if str(root_dir) not in sys.path:
    sys.path.append(str(root_dir))
import re
from tkinter import TclError, filedialog, messagebox
import customtkinter as ctk
from PIL import Image
from model.gmail_mail import (
    marcar_correo_recibido_local,
    obtener_adjunto_correo_gmail,
    obtener_correos_gmail,
    obtener_detalle_correo_gmail,
)
from model.document_store import (
    guardar_documento, registrar_folio_local,
)
from views.ui_helpers import *
from controller.database_connection import Database_connection
STATUS = {
    'Recibido': ('#E6F4EE', '#22865E'),
    'No leído': ('#FFF7D5', '#775500'),
    'En atención': ('#EAF2FA', '#276C9E'),
    'Respondida': ('#E6F4EE', '#22865E'), 
    'Turnada': ('#F5E8EE', '#801537')
}
MAIL_REFRESH_INTERVAL_MS = 60_000
MAIL_STATUS_INITIAL = 'Bandeja de Gmail: filtrando correos por folio.'


def _nombre_adjunto_seguro(filename):
    filename = Path(filename).name
    filename = re.sub(r'[\x00-\x1f<>:"/\\|?*]', '_', filename).strip(' .')
    return filename or 'adjunto'


class AppGestiónInstitucional(Shell):
    def __init__(self, master):
        super().__init__(master, 'Correspondencia')
        self.records = []
        self._mail_loading = False
        self._mail_refresh_started = False
        self._mail_refresh_in_progress = False
        self._mail_refresh_job = None
        self._mail_last_refresh_at = None
        self.page_size = 25
        self.current_page = 0
        self.filtered_records = []
        self._compact_table = None

        if not self.puede_ver_correspondencia:
            self._construir_inicio_local()
            return
        
        self.content = ctk.CTkFrame(self.body, fg_color='transparent')
        self.content.pack(fill='both', expand=True, padx=30, pady=24)
        
        header = ctk.CTkFrame(self.content, fg_color='transparent')
        header.pack(fill='x', pady=(0, 22))
        logo = image('cvdr.jpg', 76)
        if logo is not None:
            self.logo_image = logo
            ctk.CTkLabel(header, image=self.logo_image, text='').pack(
                side='left', padx=(0, 16))
        heading = ctk.CTkFrame(header, fg_color='transparent')
        heading.pack(side='left')
        label(heading, 'Correspondencia', 30).pack(anchor='w')
        label(heading, 'Bandeja de Gmail · folios detectados', 15, MUTED).pack(anchor='w')
        
        self.refresh_mail_button = button(
            header, 'Actualizar correos',
            self.actualizar_correos,
            width=190, height=46)
        self.refresh_mail_button.pack(
            side='right', anchor='n', padx=(0, 12), pady=10)
        button(header, '✦  Crear oficio', self.crear_documento, primary=True,
               width=200, height=46).pack(side='right', anchor='n', pady=10)
        
        metrics = ctk.CTkFrame(self.content, fg_color='transparent')
        metrics.pack(fill='x', pady=(0, 22))
        metrics.grid_columnconfigure((0, 1, 2), weight=1, uniform='metrics')
        
        self.metric_value_labels = {}
        for index, (title, value, subtitle, color, soft, symbol) in enumerate([
            ('CORREOS TOTALES', '0', 'En el buzón', ACCENT, PINK, '▣'),
            ('NO LEÍDOS', '0', 'Pendientes de revisar', BLUE, '#EAF2FA', '◷'),
            ('EN SEGUIMIENTO', '0', 'Activos', GREEN, '#E6F4EE', '✓')]):
            
            tile = card(metrics, height=124)
            tile.grid(row=0, column=index, sticky='nsew', padx=(0, 18 if index < 2 else 0))
            tile.grid_propagate(False)
            tile.grid_columnconfigure(0, weight=1)
            label(tile, title, 12, MUTED, True, height=20).grid(row=0, column=0, sticky='w', padx=20, pady=(16, 0))
            amount = ctk.CTkFrame(tile, fg_color='transparent')
            amount.grid(row=1, column=0, sticky='w', padx=20, pady=(0, 3))
            self.metric_value_labels[title] = label(amount, value, 34)
            self.metric_value_labels[title].pack(side='left')
            label(amount, subtitle, 12, color).pack(side='left', padx=(14, 0), pady=(10, 0))
            label(tile, symbol, 24, color, width=42, height=42, fg_color=soft, corner_radius=12).place(relx=1, x=-20, y=18, anchor='ne')
            
        self.table_card = card(self.content)
        self.table_card.pack(fill='both', expand=True)
        
        table_top = ctk.CTkFrame(self.table_card, fg_color='transparent')
        table_top.pack(fill='x', padx=24, pady=(20, 12))
        title = ctk.CTkFrame(table_top, fg_color='transparent')
        title.pack(side='left')
        label(title, 'Correspondencia reciente', 23).pack(anchor='w')
        self.mail_summary = label(
            title, MAIL_STATUS_INITIAL,
            14, MUTED,
        )
        self.mail_summary.pack(anchor='w')
        
        filters = ctk.CTkFrame(self.table_card, fg_color='transparent')
        filters.pack(fill='x', padx=24, pady=(0, 16))
        self.filter_entry = entry(
            filters, '⌕  Filtrar esta bandeja...',
            fg_color=SOFT, border_width=0, height=40,
        )
        self.filter_entry.pack(side='left', fill='x', expand=True, padx=(0, 12))
        self.state_filter = select(
            filters, ['Todos', 'No leído', 'Recibido'],
            lambda value: self.filter_rows(), 160,
        )
        self.state_filter.pack(side='right')
        
        self.rows = ctk.CTkScrollableFrame(
            self.table_card, fg_color=WHITE, corner_radius=0,
            scrollbar_button_color=ACCENT,
            scrollbar_button_hover_color=WINE)
        self.rows.pack(fill='both', expand=True, padx=1)
        
        footer = ctk.CTkFrame(self.table_card, fg_color='transparent')
        footer.pack(fill='x', padx=22, pady=12)
        self.count_label = label(footer, 'Mostrando 0 registros', 12, MUTED)
        self.count_label.pack(side='left')
        
        paging = ctk.CTkFrame(footer, fg_color='transparent')
        paging.pack(side='right')
        
        self.previous_page_button = button(
            paging, '‹', lambda: self._cambiar_pagina(-1),
            width=34, height=32, border_width=0, corner_radius=6,
            font=font(12))
        self.previous_page_button.pack(side='left', padx=3)
        self.page_label = label(paging, '1 / 1', 12, MUTED, width=54)
        self.page_label.pack(side='left', padx=4)
        self.next_page_button = button(
            paging, '›', lambda: self._cambiar_pagina(1),
            width=34, height=32, border_width=0, corner_radius=6,
            font=font(12))
        self.next_page_button.pack(side='left', padx=3)
                
        self.filter_entry.bind('<KeyRelease>', self.filter_rows)
        self.main.bind('<Configure>', self._ajustar_tabla)
        self.render_rows(self.records)

    def _construir_inicio_local(self):
        self.title('Gestión Institucional - Generar oficio')
        content = ctk.CTkFrame(self.body, fg_color='transparent')
        content.pack(fill='both', expand=True, padx=36, pady=32)
        label(content, 'Gestión de oficios', 30, TEXT, True).pack(anchor='w')
        label(
            content,
            f'Bienvenido, {self.usuario}.',
            15, MUTED, wraplength=850, justify='left',
        ).pack(anchor='w', pady=(6, 24))

        panel = card(content)
        panel.pack(fill='x', pady=(0, 18))
        label(panel, 'Crear un oficio nuevo', 21, TEXT, True).pack(
            anchor='w', padx=24, pady=(22, 6))
        label(
            panel,
            'Reserva un folio y captura el documento en Word.',
            13, MUTED,
        ).pack(anchor='w', padx=24, pady=(0, 16))
        button(
            panel, '✦  Crear oficio', self.crear_documento,
            primary=True, width=220, height=48,
        ).pack(anchor='w', padx=24, pady=(0, 22))

        accesos = ctk.CTkFrame(content, fg_color='transparent')
        accesos.pack(fill='x')
        pantallas = [
            ('Oficios enviados', 'enviados.py'),
            ('Reportes', 'reportes.py'),
        ]
        if self.puede_consultar_global:
            pantallas.insert(0, ('Dashboard institucional', 'dashboard.py'))
        for texto, pantalla in pantallas:
            button(
                accesos, texto,
                lambda archivo=pantalla: open_screen(self, archivo),
                width=220, height=44,
            ).pack(side='left', padx=(0, 12))

    def actualizar_correos(self):
        if not self.puede_ver_correspondencia:
            return
        if not self._correo_widgets_existen():
            return
        if self._mail_refresh_in_progress:
            return
        now = time.monotonic()
        if self._mail_last_refresh_at is not None:
            elapsed = now - self._mail_last_refresh_at
            if elapsed < MAIL_REFRESH_INTERVAL_MS / 1000:
                remaining = int(MAIL_REFRESH_INTERVAL_MS / 1000 - elapsed)
                self.mail_summary.configure(
                    text=f'La siguiente actualización estará disponible en '
                         f'{remaining + 1} segundos.')
                return
        self._mail_last_refresh_at = now
        self._mail_refresh_in_progress = True
        self._mail_loading = True
        try:
            self.refresh_mail_button.configure(
                state='disabled', text='Actualizando...')
            self.mail_summary.configure(text='Consultando Gmail...')
            self.filter_rows()
        except TclError:
            self._mail_refresh_in_progress = False
            return

        def consultar():
            try:
                records, pending_count = obtener_correos_gmail()
            except (ConnectionError, OSError, RuntimeError, ValueError) as error:
                try:
                    self.after(
                        0, lambda error=error:
                        self._mostrar_resultado_correos(error=error))
                except (RuntimeError, TclError):
                    pass
                return
            try:
                self.after(
                    0, lambda records=records, pending_count=pending_count:
                    self._mostrar_resultado_correos(
                        records=records, pending_count=pending_count))
            except (RuntimeError, TclError):
                pass

        threading.Thread(target=consultar, daemon=True).start()

    def on_show(self):
        super().on_show()
        if (not self.puede_ver_correspondencia
                or self._mail_refresh_started
                or not self._correo_widgets_existen()):
            return
        self._mail_refresh_started = True
        self.actualizar_correos()
        self._mail_refresh_job = self.after(
            MAIL_REFRESH_INTERVAL_MS, self._actualizar_correos_periodicamente)

    def _actualizar_correos_periodicamente(self):
        if not self._correo_widgets_existen():
            return
        self.actualizar_correos()
        try:
            self._mail_refresh_job = self.after(
                MAIL_REFRESH_INTERVAL_MS,
                self._actualizar_correos_periodicamente)
        except (RuntimeError, TclError):
            self._mail_refresh_job = None

    def _mostrar_resultado_correos(
            self, records=None, pending_count=0, error=None):
        self._mail_refresh_in_progress = False
        self._mail_loading = False
        if not self._correo_widgets_existen():
            return
        try:
            self.refresh_mail_button.configure(
                state='normal', text='Actualizar correos')
            if error is not None:
                self.mail_summary.configure(
                    text=f'No se pudieron actualizar los correos de Gmail: {error}')
                self.filter_rows()
                return
            self.records = records or []
            self._actualizar_metricas_correos()
            if pending_count:
                self.mail_summary.configure(
                    text=(f'Analizando el resto de la bandeja: '
                          f'{pending_count} mensajes pendientes · '
                          f'{len(self.records)} coincidencias encontradas'))
            self.filter_rows()
        except TclError:
            return

    def _correo_widgets_existen(self):
        try:
            return bool(
                self.winfo_exists()
                and self.refresh_mail_button.winfo_exists()
                and self.mail_summary.winfo_exists()
            )
        except TclError:
            return False

    def destroy(self):
        if self._mail_refresh_job is not None:
            try:
                self.after_cancel(self._mail_refresh_job)
            except (RuntimeError, TclError):
                pass
        super().destroy()

    def _actualizar_metricas_correos(self):
        no_leidos = sum(r[8] == 'No leído' for r in self.records)
        en_seguimiento = sum(r[8] in ('En atención', 'Turnada') for r in self.records)
        recibidos = sum(r[8] == 'Recibido' for r in self.records)
        con_folio = sum(bool(r[0]) for r in self.records)
        coincidentes = sum(bool(r[10]) for r in self.records)
        self.metric_value_labels['CORREOS TOTALES'].configure(
            text=str(len(self.records)))
        self.metric_value_labels['NO LEÍDOS'].configure(text=str(no_leidos))
        self.metric_value_labels['EN SEGUIMIENTO'].configure(
            text=str(en_seguimiento))
        self.mail_summary.configure(
            text=(f'{len(self.records)} correos en bandeja · {con_folio} con folio · '
                  f'{recibidos} leídos' +
                  (f' · {coincidentes} con posible folio repetido'
                   if coincidentes else ''))
            if self.records else
            'Bandeja actualizada · No hay correos que coincidan con un folio'
        )
        self.nav_buttons['Correspondencia'].configure(
            text=f'Correspondencia · {len(self.records)}')

    def _mostrar_correo_leido(self, message_id):
        marcar_correo_recibido_local(message_id)
        self.records = [
            record[:8] + ('Recibido',) + record[9:]
            if len(record) > 14 and record[14] == message_id else record
            for record in self.records
        ]
        self._actualizar_metricas_correos()
        self.filter_rows()

    def _abrir_correo(self, record):
        if len(record) <= 14 or not record[14]:
            return

        dialog = ctk.CTkToplevel(self)
        dialog.title('Contenido del correo')
        dialog.geometry('760x620')
        dialog.minsize(580, 420)
        dialog.transient(self.winfo_toplevel())

        content = ctk.CTkFrame(dialog, fg_color='transparent')
        content.pack(fill='both', expand=True, padx=24, pady=20)
        content.grid_columnconfigure(0, weight=1)
        content.grid_rowconfigure(4, weight=1)
        label(
            content, record[2] or 'Sin asunto', 21, TEXT, True,
            wraplength=680, justify='left', anchor='w',
        ).grid(row=0, column=0, sticky='ew', pady=(0, 12))
        sender = record[3]
        if len(record) > 13 and record[13] and record[13] != sender:
            sender = f'{sender} <{record[13]}>'
        label(
            content, f'Remitente: {sender}', 13, MUTED, anchor='w',
        ).grid(row=1, column=0, sticky='ew', pady=2)
        label(
            content, f'Folio: {record[0] or "Sin folio"}', 13, MUTED,
            anchor='w',
        ).grid(row=2, column=0, sticky='ew', pady=2)
        label(
            content, f'Fecha: {record[9]}', 13, MUTED, anchor='w',
        ).grid(row=3, column=0, sticky='ew', pady=(2, 12))
        label(
            content, 'Adjuntos PDF y DOCX', 13, TEXT, True, anchor='w',
        ).grid(row=4, column=0, sticky='ew', pady=(4, 6))
        attachments_frame = ctk.CTkScrollableFrame(
            content, height=104, fg_color=SOFT,
        )
        attachments_frame.grid(row=5, column=0, sticky='ew', pady=(0, 12))
        label(
            attachments_frame, 'Buscando adjuntos...', 12, MUTED,
        ).pack(anchor='w', padx=10, pady=8)
        body_text = ctk.CTkTextbox(content, wrap='word')
        body_text.grid(row=6, column=0, sticky='nsew')
        body_text.insert('1.0', 'Cargando contenido del correo...')
        body_text.configure(state='disabled')
        button(
            content, 'Cerrar', dialog.destroy, width=120, height=38,
        ).grid(row=7, column=0, sticky='e', pady=(14, 0))
        content.grid_rowconfigure(6, weight=1)

        def cargar_contenido():
            try:
                body, attachments = obtener_detalle_correo_gmail(record[14])
            except (ConnectionError, OSError, RuntimeError, ValueError) as error:
                try:
                    self.after(
                        0,
                        lambda error=error: self._mostrar_detalle_correo(
                            dialog, body_text, attachments_frame, record,
                            error=error),
                    )
                except (RuntimeError, TclError):
                    pass
                return
            try:
                self.after(
                    0,
                    lambda body=body, attachments=attachments:
                    self._mostrar_detalle_correo(
                        dialog, body_text, attachments_frame, record,
                        body=body, attachments=attachments),
                )
            except (RuntimeError, TclError):
                pass

        threading.Thread(target=cargar_contenido, daemon=True).start()

    def _mostrar_detalle_correo(
            self, dialog, body_text, attachments_frame, record,
            body=None, attachments=None, error=None):
        try:
            if not dialog.winfo_exists():
                return
            body_text.configure(state='normal')
            body_text.delete('1.0', 'end')
            if error is not None:
                text = f'No se pudo cargar el contenido del correo:\n{error}'
                self._mostrar_adjuntos(
                    dialog, attachments_frame, record[14], [],
                    error='No se pudieron consultar los adjuntos.')
            else:
                self._mostrar_correo_leido(record[14])
                text = body.strip() or 'El correo no contiene texto legible.'
                self._mostrar_adjuntos(
                    dialog, attachments_frame, record[14], attachments or [])
            body_text.insert('1.0', text)
            body_text.configure(state='disabled')
        except TclError:
            return

    def _mostrar_adjuntos(
            self, dialog, attachments_frame, message_id, attachments,
            error=None):
        for child in attachments_frame.winfo_children():
            child.destroy()
        if error is not None:
            label(attachments_frame, error, 12, ACCENT).pack(
                anchor='w', padx=10, pady=8)
            return
        if not attachments:
            label(
                attachments_frame, 'No hay adjuntos PDF o DOCX.', 12, MUTED,
            ).pack(anchor='w', padx=10, pady=8)
            return
        for attachment in attachments:
            row = ctk.CTkFrame(attachments_frame, fg_color='transparent')
            row.pack(fill='x', padx=6, pady=4)
            filename = _nombre_adjunto_seguro(attachment['filename'])
            label(
                row, filename, 12, TEXT, anchor='w',
            ).pack(side='left', fill='x', expand=True, padx=(4, 8))
            if attachment['extension'] == '.pdf':
                button(
                    row, 'Ver PDF',
                    lambda current=attachment:
                    self._procesar_adjunto(
                        dialog, message_id, current, abrir_pdf=True),
                    width=82, height=30,
                ).pack(side='right', padx=(4, 0))
            button(
                row, 'Descargar',
                lambda current=attachment:
                self._procesar_adjunto(dialog, message_id, current),
                width=92, height=30,
            ).pack(side='right', padx=(4, 0))

    def _procesar_adjunto(
            self, dialog, message_id, attachment, abrir_pdf=False):
        filename = _nombre_adjunto_seguro(
            str(attachment.get('filename') or ''))
        if not filename:
            messagebox.showerror(
                'Adjunto', 'Gmail devolvió un nombre de archivo vacío.',
                parent=dialog,
            )
            return
        if abrir_pdf:
            try:
                file_descriptor, destination = tempfile.mkstemp(
                    prefix='gestion_gmail_', suffix='.pdf')
                os.close(file_descriptor)
            except OSError as error:
                messagebox.showerror('Adjunto', str(error), parent=dialog)
                return
        else:
            destination = filedialog.asksaveasfilename(
                parent=dialog,
                title='Guardar adjunto',
                initialfile=filename,
                defaultextension=Path(filename).suffix,
                filetypes=(
                    ('PDF', '*.pdf'),
                    ('Documento Word', '*.docx'),
                ),
            )
            if not destination:
                return

        def descargar():
            try:
                content = obtener_adjunto_correo_gmail(
                    message_id, attachment)
                Path(destination).write_bytes(content)
                if abrir_pdf:
                    os.startfile(destination)
            except (OSError, RuntimeError, ValueError) as error:
                try:
                    self.after(
                        0,
                        lambda error=error: self._mostrar_error_adjunto(
                            dialog, error),
                    )
                except (RuntimeError, TclError):
                    pass
                return
            if not abrir_pdf:
                try:
                    self.after(
                        0,
                        lambda: self._mostrar_descarga_completa(
                            dialog, destination),
                    )
                except (RuntimeError, TclError):
                    pass

        threading.Thread(target=descargar, daemon=True).start()

    def _mostrar_error_adjunto(self, dialog, error):
        try:
            parent = dialog if dialog.winfo_exists() else self
            messagebox.showerror(
                'Adjunto', f'No se pudo procesar el archivo:\n{error}',
                parent=parent,
            )
        except TclError:
            return

    def _mostrar_descarga_completa(self, dialog, destination):
        try:
            parent = dialog if dialog.winfo_exists() else self
            messagebox.showinfo(
                'Adjunto', f'El archivo se guardó en:\n{destination}',
                parent=parent,
            )
        except TclError:
            return

    def navigate(self, name):
        if not self.puede_ver_correspondencia:
            if name == 'Generar oficio':
                return
            return super().navigate(name)
        if name == 'Generar oficio':
            self.crear_documento()
        elif name == 'Enviados':
            open_screen(self, 'enviados.py')
        elif name.startswith('Correspondencia'):
            self.state_filter.set('Todos')
            self.filter_rows()
        else:
            return super().navigate(name)

    def crear_documento(self):
        """Reserva un folio nuevo y abre el flujo: folio reservado → crear documento → PDF."""
        if not self.usuario_id:
            messagebox.showerror(
                'Crear documento',
                'No se encontró el identificador de tu cuenta local. '
                'Cierra sesión y vuelve a iniciar sesión.',
                parent=self,
            )
            return
        try:
            folio = Database_connection().reservar_borrador(
                self.usuario_id,
                self.usuario,
            )
            registrar_folio_local(folio)
        except (ConnectionError, OSError, RuntimeError, ValueError) as error:
            messagebox.showerror('Crear documento', str(error), parent=self)
            return
        open_screen(self, 'folio_reservado.py', folio)

    def retomar_borrador(self):
        if not self.usuario_id:
            messagebox.showerror(
                'Retomar borrador',
                'No se encontró el identificador de tu cuenta local. '
                'Cierra sesión y vuelve a iniciar sesión.',
                parent=self,
            )
            return
        try:
            borradores = Database_connection().listar_borradores(
                self.usuario_id, self.usuario_email)
        except (ConnectionError, RuntimeError) as error:
            messagebox.showerror('Retomar borrador', str(error), parent=self)
            return

        if not borradores:
            messagebox.showinfo(
                'Retomar borrador',
                'No tienes borradores pendientes.',
                parent=self,
            )
            return

        ventana = ctk.CTkToplevel(self)
        ventana.title('Retomar borrador')
        ventana.geometry('620x460')
        ventana.transient(self.winfo_toplevel())
        ventana.grab_set()
        label(ventana, 'Borradores pendientes', 21, TEXT, True).pack(
            anchor='w', padx=22, pady=(20, 12))
        lista = ctk.CTkScrollableFrame(ventana, fg_color='transparent')
        lista.pack(fill='both', expand=True, padx=14, pady=(0, 16))

        for borrador in borradores:
            actualizado = borrador['actualizado_en'].strftime('%d/%m/%Y %H:%M')
            asunto = borrador['asunto'] or 'Sin asunto'
            accion = (
                'Generar PDF' if borrador['estado'] == 'Creado'
                else 'Continuar borrador'
            )
            pantalla = (
                'folio_reservado.py' if borrador['estado'] == 'Creado'
                else 'crear_documento.py'
            )
            button(
                lista,
                f"{borrador['folio']}  ·  {asunto}  ·  {accion}\n"
                f"Actualizado: {actualizado}",
                lambda folio=borrador['folio'], estado=borrador['estado'],
                archivo=pantalla: self._abrir_borrador(
                    ventana, folio, estado, archivo,
                ),
                height=58,
                anchor='w',
            ).pack(fill='x', padx=6, pady=5)

    def _abrir_borrador(self, ventana, folio, estado, pantalla):
        try:
            registrar_folio_local(folio)
            if estado == 'Creado':
                borrador = Database_connection().obtener_borrador(
                    folio, self.usuario_id, self.usuario_email)
                if borrador is None:
                    raise ValueError(
                        'No se encontró el contenido guardado para este folio.'
                    )
                guardar_documento(
                    borrador['asunto'],
                    borrador['area_emisora'],
                    borrador['recepcion'],
                    borrador['cuerpo'],
                    folio=folio,
                )
        except (ConnectionError, OSError, RuntimeError, ValueError) as error:
            messagebox.showerror('Retomar documento', str(error), parent=self)
            return
        ventana.destroy()
        open_screen(self, pantalla, folio)

    @staticmethod
    def matching(records, query='', state='Todos'):
        terms = query.casefold().split()
        return [
            record for record in records
            if all(term in ' '.join(record).casefold() for term in terms)
            and (state == 'Todos' or record[8] == state)
        ]

    def filter_rows(self, event=None):
        records = self.matching(
            self.records, self.filter_entry.get(), self.state_filter.get(),
        )
        self.current_page = 0
        self.render_rows(records)

    @staticmethod
    def page_slice(records, page, page_size):
        if page_size < 1:
            raise ValueError('El tamaño de página debe ser mayor que cero.')
        total_pages = max(1, (len(records) + page_size - 1) // page_size)
        page = min(max(page, 0), total_pages - 1)
        start = page * page_size
        return records[start:start + page_size], page, total_pages

    def _cambiar_pagina(self, desplazamiento):
        self.current_page += desplazamiento
        self.render_rows()

    def _ajustar_tabla(self, event):
        compacto = event.width < 1150
        if compacto != self._compact_table:
            self._compact_table = compacto
            self.render_rows()

    def render_rows(self, records=None):
        if records is not None:
            self.filtered_records = list(records)
        for child in self.rows.winfo_children():
            child.destroy()
        page_records, self.current_page, total_pages = self.page_slice(
            self.filtered_records, self.current_page, self.page_size)
        self.page_label.configure(text=f'{self.current_page + 1} / {total_pages}')
        self.previous_page_button.configure(
            state='normal' if self.current_page > 0 else 'disabled')
        self.next_page_button.configure(
            state='normal' if self.current_page + 1 < total_pages else 'disabled')
        if self.filtered_records:
            first = self.current_page * self.page_size + 1
            last = first + len(page_records) - 1
            self.count_label.configure(
                text=f'Mostrando {first}–{last} de {len(self.filtered_records)}')
        else:
            self.count_label.configure(text='Mostrando 0 registros')

        compacto = self._compact_table
        if compacto is None:
            compacto = self.main.winfo_width() < 1150
            self._compact_table = compacto
        if compacto:
            for record in page_records:
                self._render_compact_record(record)
            if not page_records:
                self._render_empty_message()
            return

        columns = (
            ('FOLIO', 0.14),
            ('ASUNTO', 0.25),
            ('REMITENTE', 0.18),
            ('ESTADO', 0.15),
            ('FECHA', 0.14),
            ('DETALLES', 0.14),
        )
        column_positions = []
        position = 0
        for name, proportion in columns:
            column_positions.append((position, proportion))
            position += proportion

        def row_frame(background, height):
            frame = ctk.CTkFrame(
                self.rows, fg_color=background, corner_radius=0,
                height=height)
            frame.pack(fill='x')
            frame.pack_propagate(False)
            return frame

        def table_cell(parent, index):
            start, proportion = column_positions[index]
            cell = ctk.CTkFrame(parent, fg_color='transparent')
            cell.place(
                relx=start, rely=0, relwidth=proportion, relheight=1,
            )
            return cell

        head = row_frame(SOFT, 42)
        for index, (name, _) in enumerate(columns):
            label(head, name, 11, MUTED, True, anchor='w').place(
                relx=column_positions[index][0], rely=0.5,
                x=10, anchor='w',
            )

        for record in page_records:
            row = row_frame(WHITE, 72)
            folio = table_cell(row, 0)
            label(folio, record[0] or 'Sin folio', 12, ACCENT, True,
                  anchor='w').pack(anchor='w', padx=10, pady=(8, 0))
            label(folio, record[1], 10, MUTED, True,
                  anchor='w').pack(anchor='w', padx=10, pady=(3, 0))
            if len(record) > 11 and record[10]:
                label(
                    folio, f'⚠ Repetido ({record[11]})', 10, '#A34C09',
                    True, fg_color='#FFF4D9', corner_radius=6,
                ).pack(anchor='w', padx=10, pady=(3, 0))

            subject = table_cell(row, 1)
            _, subject_proportion = column_positions[1]
            subject_width = max(
                100, int(self.rows.winfo_width() * subject_proportion) - 24,
            )
            subject_label = label(
                subject, self.fit_subject(record[2], subject_width),
                14, TEXT, anchor='w',
            )
            subject_label.pack(anchor='w', padx=10, pady=(8, 0))

            area = table_cell(row, 2)
            _, area_proportion = column_positions[2]
            area_width = max(
                100, int(self.rows.winfo_width() * area_proportion) - 24,
            )
            label(area, record[3], 12, TEXT, anchor='w',
                  wraplength=area_width, justify='left').pack(
                      anchor='w', padx=10, pady=(8, 0))
            if len(record) > 13 and record[13] and record[13] != record[3]:
                label(area, record[13], 10, MUTED, anchor='w',
                      wraplength=area_width, justify='left').pack(
                          anchor='w', padx=10, pady=(2, 0))

            status = table_cell(row, 3)
            status_bg, status_fg = STATUS[record[8]]
            label(status, record[8], 11, status_fg, True, height=26,
                  fg_color=status_bg, corner_radius=13).place(
                      relx=0, rely=.5, x=10, anchor='w')

            date_cell = table_cell(row, 4)
            label(date_cell, record[9], 12, MUTED,
                  anchor='w').place(relx=0, rely=.5, x=10, anchor='w')
            details_cell = table_cell(row, 5)
            button(
                details_cell, 'Detalles',
                lambda current_record=record:
                self._abrir_correo(current_record),
                width=88, height=32,
            ).place(relx=.5, rely=.5, anchor='center')
            ctk.CTkFrame(
                self.rows, height=1, fg_color=LINE, corner_radius=0,
            ).pack(fill='x', padx=10)
        if not page_records:
            self._render_empty_message()

    def _render_empty_message(self):
        empty_text = (
            'Cargando correos...' if self._mail_loading
            else 'No se encontraron resultados o correos.'
        )
        label(self.rows, empty_text, 15, MUTED).pack(pady=36)

    def _render_compact_record(self, record):
        row = card(self.rows, fg_color=SOFT, corner_radius=9)
        row.pack(fill='x', padx=12, pady=6)
        heading = ctk.CTkFrame(row, fg_color='transparent')
        heading.pack(fill='x', padx=14, pady=(11, 3))
        label(heading, record[0] or 'Sin folio', 12, ACCENT, True).pack(side='left')
        button(
            heading, 'Detalles',
            lambda current_record=record: self._abrir_correo(current_record),
            width=88, height=30,
        ).pack(side='right', padx=(8, 0))
        label(heading, record[9], 11, MUTED).pack(side='right')
        subject_label = label(
            row, record[2] or '(Sin asunto)', 14, TEXT, True,
            anchor='w', wraplength=max(350, self.main.winfo_width() - 330),
            justify='left',
        )
        subject_label.pack(fill='x', padx=14, pady=(2, 3))
        label(
            row,
            f'{record[3]}'
            + (f' <{record[13]}>' if len(record) > 13 and record[13]
               and record[13] != record[3] else '')
            + f'  ·  {record[8]}',
            11, MUTED, anchor='w',
            wraplength=max(350, self.main.winfo_width() - 330),
            justify='left',
        ).pack(fill='x', padx=14, pady=(0, 11))

    @staticmethod
    def fit_subject(text, max_width):
        measure = font(14)
        if measure.measure(text) <= max_width:
            return text
        shortened = text.rstrip('.')
        while shortened and measure.measure(shortened + '…') > max_width:
            shortened = shortened[:-1]
        return shortened.rstrip() + '…'
