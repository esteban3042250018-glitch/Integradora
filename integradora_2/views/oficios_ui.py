"""Dashboard institucional y gestión de oficios por área."""
from pathlib import Path
import os
import re
import shutil
from tkinter import filedialog, messagebox
import customtkinter as ctk
from views.ui_helpers import Shell, BG, WHITE, TEXT, MUTED, ACCENT, GREEN, BLUE, PINK, LINE, button, card, entry, select, label, open_screen
from model.oficios import (
    listar_oficios_dashboard, listar_oficios_area, obtener_archivos_oficio,
    marcar_enviado, marcar_aprobado, marcar_acusado,
    obtener_historial_estados,
)

COLORES = {
    'creado': ('#FFF4D6', '#946200'), 'creado / reservado': ('#FFF4D6', '#946200'),
    'enviado': ('#E8F1FF', '#2459A6'), 'aprobado': ('#E7F6EC', '#217346'),
    'acusado': ('#F2EAFE', '#7040A0'),
}


def _fecha_texto(valor):
    if hasattr(valor, 'strftime'):
        return valor.strftime('%d/%m/%Y %H:%M')
    return str(valor or 'Sin registro')


def _ruta_archivo_principal(registro):
    if not registro.get('ruta'):
        return None
    ruta = Path(str(registro['ruta'])).expanduser()
    if ruta.is_file():
        return ruta
    if ruta.is_dir():
        candidatos = sorted(
            p for p in ruta.iterdir()
            if p.is_file() and p.suffix.lower() in {'.pdf', '.doc', '.docx'}
        )
        principales = [
            p for p in candidatos if p.stem.casefold().startswith('oficio_')
        ]
        opciones = principales or candidatos
        # Priorizar el PDF del oficio, nunca una aprobación o un acuse.
        return next(
            (p for p in opciones if p.suffix.lower() == '.pdf'),
            opciones[0] if opciones else None,
        )
    return None


def _carpeta_oficio(registro):
    ruta = Path(str(registro.get('ruta') or '')).expanduser()
    return ruta if ruta.is_dir() or not ruta.suffix else ruta.parent


def _copiar_adjunto(registro, tipo, origen=None):
    if not origen:
        origen = filedialog.askopenfilename(
            title=f'Seleccionar {tipo.lower()}',
            filetypes=[('Documentos e imágenes', '*.pdf *.doc *.docx *.png *.jpg *.jpeg *.webp'), ('Todos los archivos', '*.*')],
        )
    if not origen:
        return None
    origen = Path(origen).expanduser()
    if not origen.is_file():
        raise ValueError('El archivo seleccionado no existe.')
    carpeta = _carpeta_oficio(registro)
    if not str(carpeta) or str(carpeta) == '.':
        raise ValueError('El oficio no tiene una ruta de carpeta válida registrada.')
    carpeta.mkdir(parents=True, exist_ok=True)
    folio_seguro = re.sub(
        r'[\\/:*?"<>|]', '_', str(registro.get('folio') or 'oficio'),
    )
    destino = carpeta / f'{tipo}_{folio_seguro}{origen.suffix.lower()}'
    if destino.exists():
        from datetime import datetime
        destino = carpeta / (
            f'{tipo}_{folio_seguro}_{datetime.now():%Y%m%d_%H%M%S}'
            f'{origen.suffix.lower()}'
        )
    shutil.copy2(origen, destino)
    return str(destino.resolve())


def _activar_drop(widget, callback):
    """Activa drag-and-drop si TkDND está instalado; conserva selector como alternativa."""
    try:
        from tkinterdnd2 import TkinterDnD
        TkinterDnD._require(widget)
        widget.tk.call('package', 'require', 'tkdnd')
        widget.tk.call('tkdnd::drop_target', 'register', widget._w, '*')
        def recibir(datos):
            try:
                # %D entrega la lista Tcl de rutas y respeta espacios en nombres.
                rutas = widget.tk.splitlist(datos)
                if rutas:
                    callback(str(rutas[0]))
            except Exception as error:
                messagebox.showerror('Arrastrar archivo', str(error), parent=widget)
        comando = widget.register(recibir)
        widget.tk.call('bind', widget._w, '<<Drop>>', f'{comando} %D')
        return True
    except Exception:
        return False


class ListaOficiosApp(Shell):
    modo = 'dashboard'

    def __init__(self, master):
        general = self.modo == 'dashboard'
        super().__init__(master, 'Dashboard' if general else 'Enviados', scrollable=False)
        self.registros = []
        self.error_carga = ''
        contenido = ctk.CTkFrame(self.body, fg_color='transparent')
        contenido.pack(fill='both', expand=True, padx=28, pady=20)
        cabecera = ctk.CTkFrame(contenido, fg_color='transparent')
        cabecera.pack(fill='x')
        button(cabecera, 'Actualizar', self.cargar, width=120).pack(side='right')
        button(cabecera, 'Reportes', lambda: open_screen(self, 'reportes.py', self.modo),
               width=112).pack(side='right', padx=8)
        label(cabecera, 'Dashboard institucional' if general else 'Enviados', 30, TEXT, True).pack(anchor='w')
        label(cabecera, 'Seguimiento de oficios de todas las áreas.' if general else
              'Seguimiento de los oficios de tus áreas, desde la reserva hasta el acuse.', 13, MUTED).pack(anchor='w')

        resumen = ctk.CTkFrame(contenido, fg_color='transparent')
        resumen.pack(fill='x', pady=16)
        resumen.grid_columnconfigure((0, 1, 2), weight=1, uniform='resumen')
        self.metricas = []
        titulos = ('Oficios registrados', 'Áreas con oficios' if general else 'En estado enviado', 'En estado acusado')
        for i, (titulo, color) in enumerate(zip(titulos, (ACCENT, BLUE, GREEN))):
            tarjeta = card(resumen)
            tarjeta.grid(row=0, column=i, sticky='ew', padx=(0 if i == 0 else 10, 0))
            label(tarjeta, titulo, 12, MUTED, True).pack(anchor='w', padx=18, pady=(10, 0))
            valor = label(tarjeta, '—', 28, color, True)
            valor.pack(anchor='w', padx=18, pady=(0, 10))
            self.metricas.append(valor)

        self.panel = card(contenido)
        self.panel.pack(fill='both', expand=True)
        controles = ctk.CTkFrame(self.panel, fg_color='transparent')
        controles.pack(fill='x', padx=18, pady=(14, 10))
        label(controles, 'Registro institucional' if general else 'Oficios de mis áreas', 20, TEXT, True).pack(side='left')
        self.filtro = select(controles, ['Todos los estados'], lambda _: self.mostrar(), 178)
        self.filtro.pack(side='right')
        self.cuenta = label(controles, '', 12, MUTED)
        self.cuenta.pack(side='right', padx=16)
        self.search_entry = entry(
            controles, 'Buscar por folio, asunto o área…',
            width=280, height=36,
        )
        self.search_entry.pack(side='left', fill='x', expand=True, padx=(16, 10))
        self.search_entry.bind('<KeyRelease>', lambda _: self.mostrar())
        self.lista = ctk.CTkScrollableFrame(self.panel, fg_color=WHITE, corner_radius=0,
                                            scrollbar_button_color=LINE, scrollbar_button_hover_color=MUTED)
        self.lista.pack(fill='both', expand=True, padx=8, pady=(0, 10))

    def on_show(self):
        super().on_show()
        self.title('Gestión Institucional - ' + ('Dashboard' if self.modo == 'dashboard' else 'Enviados'))
        self.cargar()

    def navigate(self, name):
        if name == ('Dashboard' if self.modo == 'dashboard' else 'Enviados'):
            self.cargar()
        else:
            super().navigate(name)

    def cargar(self):
        general = self.modo == 'dashboard'
        try:
            self.registros = listar_oficios_dashboard() if general else listar_oficios_area(self.usuario_email)
            self.error_carga = ''
        except Exception as error:
            self.registros = []
            self.error_carga = f'No se pudieron cargar los oficios: {error}'
        estados = ['Todos los estados', *sorted({str(r.get('estado') or 'Sin estado') for r in self.registros})]
        self.filtro.configure(values=estados)
        if self.filtro.get() not in estados:
            self.filtro.set(estados[0])
        oficios = {r['id_oficio']: str(r.get('estado') or '').casefold() for r in self.registros}
        areas = {r['area'] for r in self.registros if r.get('area')}
        cantidades = (len(oficios), len(areas) if general else list(oficios.values()).count('enviado'),
                      list(oficios.values()).count('acusado'))
        for control, cantidad in zip(self.metricas, cantidades):
            control.configure(text='—' if self.error_carga else str(cantidad))
        self.mostrar()

    def mostrar(self):
        for widget in self.lista.winfo_children():
            widget.destroy()
        palabras = self.search_entry.get().casefold().split()
        estado = self.filtro.get()
        visibles = []
        for r in self.registros:
            texto = ' '.join(str(r.get(c) or '') for c in ('folio', 'area', 'asunto')).casefold()
            if (estado == 'Todos los estados' or estado == (r.get('estado') or 'Sin estado')) and all(p in texto for p in palabras):
                visibles.append(r)
        self.cuenta.configure(text='' if self.error_carga else f'{len(visibles)} de {len(self.registros)} registros')
        if not visibles:
            mensaje = self.error_carga or ('No hay coincidencias. Cambia el estado o la búsqueda.'
                                           if self.registros else 'Todavía no hay oficios registrados en esta vista.')
            label(self.lista, mensaje, 14, ACCENT if self.error_carga else MUTED, wraplength=800).pack(pady=28)
        for registro in visibles:
            self._fila(registro)

    def _fila(self, registro):
        contenedor = ctk.CTkFrame(self.lista, fg_color='transparent')
        contenedor.pack(fill='x', padx=8, pady=4)
        fila = card(contenedor, corner_radius=10)
        fila.pack(fill='x')
        fila.grid_columnconfigure(0, weight=1)
        datos = ctk.CTkFrame(fila, fg_color='transparent')
        datos.grid(row=0, column=0, sticky='ew', padx=16, pady=10)
        label(datos, str(registro.get('folio') or 'Sin folio'), 11, ACCENT, True).pack(anchor='w')
        label(datos, str(registro.get('asunto') or 'Sin asunto'), 15, TEXT, True,
              wraplength=470, justify='left').pack(anchor='w')
        label(datos, str(registro.get('area') or 'Área sin identificar'), 12, MUTED).pack(anchor='w')
        estado = str(registro.get('estado') or 'Sin estado')
        fondo, tinta = COLORES.get(estado.casefold(), (BG, MUTED))
        estado_box = ctk.CTkFrame(fila, fg_color='transparent', width=210)
        estado_box.grid(row=0, column=1, sticky='w', padx=12)
        label(estado_box, estado.capitalize(), 11, tinta, True, fg_color=fondo,
              corner_radius=8, padx=10).pack(anchor='w')
        label(estado_box, 'Último cambio · ' + _fecha_texto(registro.get('fecha_estado')), 10, MUTED).pack(anchor='w')
        contenedor.texto_accion = 'Ver detalle' if self.modo == 'dashboard' else 'Gestionar oficio'
        contenedor.boton = button(fila, contenedor.texto_accion, width=140, height=36,
                                  command=lambda: self._alternar_detalle(contenedor, registro))
        contenedor.boton.grid(row=0, column=2, padx=(0, 14), pady=10)

    def _alternar_detalle(self, contenedor, registro):
        existente = getattr(contenedor, '_detalle', None)
        if existente is not None and existente.winfo_exists():
            existente.destroy()
            contenedor._detalle = None
            contenedor.boton.configure(text=contenedor.texto_accion)
            return
        contenedor.boton.configure(text='Cerrar detalle')
        detalle = ctk.CTkFrame(contenedor, fg_color='#FBFBFC', corner_radius=12, border_width=1, border_color=LINE)
        detalle.pack(fill='x', pady=(7, 2), padx=4)
        detalle.grid_columnconfigure(0, weight=1)
        contenedor._detalle = detalle
        label(detalle, 'Fecha de creación · ' + _fecha_texto(registro.get('fecha')), 12, MUTED).pack(anchor='w', padx=20, pady=(12, 0))
        if self.modo == 'enviados':
            estado_actual = str(registro.get('estado') or '').strip()
            puede_aprobar = estado_actual == 'Creado'
            puede_enviar = estado_actual == 'Aprobado'
            puede_acusar = estado_actual == 'Enviado'

            label(detalle, 'ACTUALIZAR ESTADO', 12, TEXT, True).pack(
                anchor='w', padx=20, pady=(18, 8),
            )

            # El documento primero se aprueba; solo después se habilita el envío.
            self._zona_carga(
                detalle, registro, 'Documento de aprobación', 'Aprobado',
                self._subir_aprobacion, habilitado=puede_aprobar,
            )
            boton_enviar = button(
                detalle, 'Marcar como enviado',
                lambda: self._cambiar_simple(registro, 'enviado'),
                primary=True, width=235, height=38,
            )
            boton_enviar.pack(anchor='e', padx=20, pady=(0, 10))
            if not puede_enviar:
                boton_enviar.configure(state='disabled')

            self._zona_carga(
                detalle, registro, 'Acuse (documento o captura)', 'Acuse',
                self._subir_acuse, habilitado=puede_acusar,
            )
            label(
                detalle,
                'Comentario del acuse (opcional si adjuntas un archivo)',
                11, MUTED,
            ).pack(anchor='w', padx=20, pady=(8, 3))
            comentario = ctk.CTkTextbox(detalle, height=65, font=('Segoe UI', 12))
            comentario.pack(fill='x', padx=20, pady=(0, 10))
            if not puede_acusar:
                comentario.configure(state='disabled')
            detalle._comentario_acuse = comentario

            boton_acusar = button(
                detalle, 'Registrar acuse / marcar como acusado',
                lambda: self._confirmar_acuse(registro, detalle),
                primary=True, width=310, height=38,
            )
            boton_acusar.pack(anchor='e', padx=20, pady=(0, 14))
            if not puede_acusar:
                boton_acusar.configure(state='disabled')

        label(detalle, 'ARCHIVOS DISPONIBLES', 12, TEXT, True).pack(anchor='w', padx=20, pady=(12, 8))
        self._mostrar_archivos(detalle, registro)
        self._mostrar_historial(detalle, registro)

    def _zona_carga(self, parent, registro, titulo, tipo, callback, *, habilitado=True):
        """Zona de carga amplia; mantiene visibles selector y botón de acción."""
        zona = ctk.CTkFrame(
            parent, fg_color='#F4F6F9', corner_radius=12,
            border_width=1, border_color=LINE,
        )
        zona.pack(fill='x', padx=20, pady=9)
        # La altura fija anterior (104 px) recortaba los controles en Windows.
        zona.configure(height=158)
        zona.pack_propagate(False)
        zona.grid_columnconfigure(0, weight=1)
        zona.grid_rowconfigure(0, weight=0)
        zona.grid_rowconfigure(1, weight=0)
        zona.grid_rowconfigure(2, weight=0)

        label(
            zona, f'{titulo}: arrastra un archivo aquí o selecciónalo',
            12, MUTED, True,
        ).grid(row=0, column=0, sticky='w', padx=18, pady=(13, 5))

        zona._archivo_seleccionado = None
        nombre = label(zona, 'Ningún archivo seleccionado', 11, MUTED)
        nombre.grid(row=1, column=0, sticky='w', padx=18, pady=(0, 7))
        zona._nombre_archivo = nombre

        def asignar(origen):
            zona._archivo_seleccionado = origen
            nombre.configure(text=Path(origen).name)

        controles = ctk.CTkFrame(zona, fg_color='transparent')
        controles.grid(row=2, column=0, sticky='ew', padx=14, pady=(0, 12))
        controles.grid_columnconfigure(0, weight=1)
        boton_seleccionar = button(
            controles, 'Seleccionar archivo',
            lambda: self._seleccionar_archivo(asignar),
            width=155, height=34,
        )
        boton_seleccionar.grid(row=0, column=0, sticky='w')

        texto_accion = (
            'Subir y marcar como aprobado'
            if tipo == 'Aprobado' else 'Adjuntar acuse'
        )
        boton_accion = button(
            controles, texto_accion,
            lambda: callback(registro, zona._archivo_seleccionado)
            if zona._archivo_seleccionado else messagebox.showwarning(
                'Archivo requerido',
                'Selecciona o arrastra un archivo primero.',
                parent=self,
            ),
            width=235, height=34, primary=(tipo == 'Aprobado'),
        )
        boton_accion.grid(row=0, column=1, sticky='e', padx=(10, 0))

        activo = _activar_drop(zona, asignar) if habilitado else False
        if not habilitado:
            boton_seleccionar.configure(state='disabled')
            boton_accion.configure(state='disabled')
        elif not activo:
            label(
                zona,
                'Arrastrar y soltar requiere tkinterdnd2; también puedes usar el selector.',
                10, MUTED,
            ).grid(row=3, column=0, sticky='w', padx=18, pady=(0, 8))
            zona.configure(height=176)

        setattr(parent, '_zona_' + tipo.casefold(), zona)
        return boton_accion

    def _seleccionar_archivo(self, callback):
        origen = filedialog.askopenfilename(title='Seleccionar archivo', filetypes=[('Documentos e imágenes', '*.pdf *.doc *.docx *.png *.jpg *.jpeg *.webp'), ('Todos los archivos', '*.*')])
        if origen:
            callback(origen)

    def _cambiar_simple(self, registro, accion):
        if accion != 'enviado':
            return
        if not messagebox.askyesno(
            'Confirmar envío',
            '¿Confirmas que este oficio ya fue enviado por Outlook?',
            parent=self,
        ):
            return
        try:
            marcar_enviado(registro['id_oficio'], self.usuario_email)
            messagebox.showinfo(
                'Estado actualizado',
                'El oficio se marcó como enviado y se movió a la carpeta enviados.',
                parent=self,
            )
            self.cargar()
        except Exception as error:
            messagebox.showerror('No se pudo actualizar', str(error), parent=self)

    def _subir_aprobacion(self, registro, origen):
        try:
            ruta = _copiar_adjunto(registro, 'Aprobado', origen)
            if not ruta: return
            try: marcar_aprobado(registro['id_oficio'], ruta, self.usuario_email)
            except Exception:
                Path(ruta).unlink(missing_ok=True); raise
            messagebox.showinfo('Aprobación registrada', 'El oficio quedó aprobado. Ahora puedes marcarlo como enviado.', parent=self)
            self.cargar()
        except Exception as error:
            messagebox.showerror('No se pudo registrar la aprobación', str(error), parent=self)

    def _subir_acuse(self, registro, origen):
        # Guardamos la ruta temporalmente en el registro de la interfaz.
        try:
            ruta = _copiar_adjunto(registro, 'Acuse', origen)
            if ruta:
                registro['_acuse_pendiente'] = ruta
                messagebox.showinfo('Archivo adjuntado', 'El archivo quedó preparado. Pulsa «Registrar acuse» para guardar el registro.', parent=self)
        except Exception as error:
            messagebox.showerror('No se pudo adjuntar el acuse', str(error), parent=self)

    def _confirmar_acuse(self, registro, detalle):
        ruta = registro.pop('_acuse_pendiente', None)
        comentario = detalle._comentario_acuse.get('1.0', 'end').strip() if detalle._comentario_acuse is not None else ''
        try:
            marcar_acusado(registro['id_oficio'], self.usuario_email, ruta, comentario)
            messagebox.showinfo('Acuse registrado', 'El oficio quedó acusado y se movió a la carpeta acusados.', parent=self)
            self.cargar()
        except Exception as error:
            if ruta: Path(ruta).unlink(missing_ok=True)
            messagebox.showerror('No se pudo registrar el acuse', str(error), parent=self)

    def _mostrar_archivos(self, detalle, registro):
        try:
            archivos = obtener_archivos_oficio(registro['id_oficio'], self.usuario_email, validar_area=(self.modo == 'enviados'))
            principal = _ruta_archivo_principal(registro)
            self._fila_archivo(detalle, f'Oficio original · {_fecha_texto(registro.get("fecha"))}', str(principal) if principal else None)
            for i, archivo in enumerate(archivos['aprobados'], 1):
                self._fila_archivo(detalle, f'Aprobación {i} · {_fecha_texto(archivo.get("fecha_ingreso"))}', archivo.get('ruta'))
            for i, archivo in enumerate(archivos['acuses'], 1):
                self._fila_archivo(detalle, f'Acuse {i} · {_fecha_texto(archivo.get("fecha_ingreso"))}', archivo.get('ruta'))
                if archivo.get('comentario'):
                    label(detalle, f'Comentario del acuse {i}: {archivo["comentario"]}', 11, MUTED, wraplength=850, justify='left').pack(anchor='w', padx=24, pady=(0, 5))
        except Exception as error:
            label(detalle, f'No se pudieron consultar los archivos: {error}', 11, ACCENT, wraplength=850).pack(anchor='w', padx=16, pady=6)

    def _mostrar_historial(self, detalle, registro):
        label(detalle, 'HISTORIAL DE ESTADOS', 12, TEXT, True).pack(anchor='w', padx=20, pady=(16, 7))
        try:
            historial = obtener_historial_estados(
                registro['id_oficio'], self.usuario_email,
                validar_area=(self.modo == 'enviados'))
            if not historial:
                label(detalle, 'No hay movimientos de estado registrados.', 11, MUTED).pack(anchor='w', padx=22, pady=(0, 14))
                return
            for movimiento in historial:
                vigente = bool(movimiento.get('activo'))
                linea = ctk.CTkFrame(detalle, fg_color='#F3F5F8', corner_radius=8)
                linea.pack(fill='x', padx=20, pady=3)
                estado = str(movimiento.get('estado') or 'Sin estado')
                fondo, tinta = COLORES.get(estado.casefold(), ('#EEF0F3', MUTED))
                label(linea, estado.upper(), 10, tinta, True, fg_color=fondo, corner_radius=9, padx=9, pady=4).pack(side='left', padx=10, pady=8)
                label(linea, _fecha_texto(movimiento.get('fecha_modificacion')), 11, MUTED).pack(side='left', padx=8)
                if vigente:
                    label(linea, 'ESTADO ACTUAL', 9, GREEN, True).pack(side='right', padx=12)
        except Exception as error:
            label(detalle, f'No se pudo consultar el historial: {error}', 11, ACCENT, wraplength=850).pack(anchor='w', padx=20, pady=6)

    def _fila_archivo(self, parent, titulo, ruta):
        fila = ctk.CTkFrame(parent, fg_color='transparent')
        fila.pack(fill='x', padx=16, pady=3)
        label(fila, titulo, 11, TEXT, True, width=170, anchor='w').pack(side='left')
        if ruta and Path(str(ruta)).is_file():
            label(fila, Path(str(ruta)).name, 11, MUTED).pack(side='left', fill='x', expand=True, padx=8)
            button(fila, 'Abrir', lambda p=str(ruta): self._abrir(p), width=70, height=28).pack(side='right', padx=3)
            button(fila, 'Descargar', lambda p=str(ruta): self._descargar(p), width=90, height=28).pack(side='right', padx=3)
        else:
            label(fila, 'Archivo no disponible', 11, MUTED).pack(side='left', padx=8)

    def _abrir(self, ruta):
        try:
            if not Path(ruta).is_file(): raise FileNotFoundError(ruta)
            os.startfile(str(ruta))
        except Exception as error:
            messagebox.showerror('No se pudo abrir el archivo', str(error), parent=self)

    def _descargar(self, ruta):
        origen = Path(ruta)
        destino = filedialog.asksaveasfilename(title='Guardar una copia', initialfile=origen.name, defaultextension=origen.suffix)
        if destino:
            try: shutil.copy2(origen, destino)
            except OSError as error: messagebox.showerror('Descarga', str(error), parent=self)


class DashboardOficiosApp(ListaOficiosApp):
    modo = 'dashboard'


class EnviadosApp(ListaOficiosApp):
    modo = 'enviados'
