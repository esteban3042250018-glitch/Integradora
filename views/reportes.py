"""Consulta, filtrado y exportación de reportes de correspondencia."""
import calendar
import os
from datetime import date, datetime
from tkinter import filedialog, messagebox

import customtkinter as ctk

from controller.report_archive import generar_zip_oficios
from model.areas_usuarios import listar_areas
from model.oficios import (
    ESTADOS_COMUNES,
    listar_oficios_area,
    listar_oficios_dashboard,
)
from model.reportes import filtrar_registros
from views.ui_helpers import (
    ACCENT, BG, MUTED, PINK, TEXT, Shell, button, card, entry, label, select,
)

TODAS = 'Todas las áreas'
TODOS = 'Todos los estados'
MESES = (
    'Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio', 'Julio',
    'Agosto', 'Septiembre', 'Octubre', 'Noviembre', 'Diciembre',
)


def _actualizar_fecha(campo, valor):
    campo.configure(state='normal')
    campo.delete(0, 'end')
    campo.insert(0, valor.isoformat())
    campo.configure(state='disabled')


def elegir_fecha(parent, campo):
    try:
        seleccion = date.fromisoformat(campo.get())
    except ValueError:
        seleccion = date.today()
    mes = seleccion.replace(day=1)
    ventana = ctk.CTkToplevel(parent)
    ventana.title('Seleccionar fecha')
    ventana.transient(parent)
    ventana.resizable(False, False)
    marco = ctk.CTkFrame(ventana, fg_color=BG)
    marco.pack(padx=12, pady=12)
    periodo = label(marco, '', 14, TEXT, True)
    periodo.grid(row=0, column=1, columnspan=5)

    def mover(delta):
        nonlocal mes
        anio, indice = divmod(mes.year * 12 + mes.month - 1 + delta, 12)
        if 1 <= anio <= 9999:
            mes = date(anio, indice + 1, 1)
            dibujar()

    def guardar(dia):
        _actualizar_fecha(campo, mes.replace(day=dia))
        ventana.destroy()
        parent.grab_set()

    def dibujar():
        periodo.configure(text=f'{MESES[mes.month - 1]} {mes.year}')
        for hijo in dias.winfo_children():
            hijo.destroy()
        for fila, semana in enumerate(
            calendar.Calendar(firstweekday=0).monthdayscalendar(mes.year, mes.month)
        ):
            for col, dia in enumerate(semana):
                if dia:
                    button(
                        dias, str(dia), lambda d=dia: guardar(d),
                        width=38, height=30,
                        primary=mes.replace(day=dia) == seleccion,
                    ).grid(row=fila, column=col, padx=1, pady=1)

    def cancelar():
        ventana.destroy()
        parent.grab_set()

    button(marco, '‹', lambda: mover(-1), width=36, height=32).grid(row=0, column=0)
    button(marco, '›', lambda: mover(1), width=36, height=32).grid(row=0, column=6)
    for col, nombre in enumerate(('L', 'M', 'X', 'J', 'V', 'S', 'D')):
        label(marco, nombre, 11, MUTED).grid(row=1, column=col)
    dias = ctk.CTkFrame(marco, fg_color='transparent')
    dias.grid(row=2, column=0, columnspan=7)
    dibujar()
    ventana.protocol('WM_DELETE_WINDOW', cancelar)
    ventana.bind(
        '<Escape>',
        lambda event: cancelar() if event.keysym == 'Escape' else None,
    )
    ventana.wait_visibility()
    ventana.grab_set()


class ReportesApp(Shell):
    def __init__(self, master):
        super().__init__(master, active='Reportes')
        self.alcance = (
            'dashboard' if self.puede_consultar_global else 'enviados'
        )
        self.areas = []
        self.registros_oficios = []
        self.reportes_creados = []

        outer = ctk.CTkFrame(self.body, fg_color='transparent')
        outer.pack(fill='both', expand=True, padx=28, pady=20)
        header = ctk.CTkFrame(outer, fg_color='transparent')
        header.pack(fill='x', pady=(0, 18))
        button(
            header, 'Crear reporte', self.formulario,
            primary=True, width=145,
        ).pack(side='right')
        label(header, 'Reportes', 30, TEXT, True).pack(anchor='w')
        self.subtitulo = label(header, '', 13, MUTED)
        self.subtitulo.pack(anchor='w')
        self.search_entry = entry(
            header, 'Buscar reportes por autor, estado o área...',
            width=360, height=36,
        )
        self.search_entry.pack(anchor='w', pady=(10, 0))
        self.search_entry.bind('<KeyRelease>', self._filtrar_busqueda)
        self.lista = ctk.CTkFrame(outer, fg_color='transparent')
        self.lista.pack(fill='x')

    def on_show(self):
        super().on_show()
        self.title('Gestión Institucional - Reportes')
        if self.alcance == 'dashboard':
            self.subtitulo.configure(text='Dashboard · Todas las áreas')
        else:
            self.subtitulo.configure(text='Enviados · Mis áreas')
        try:
            self.areas = [area[1] for area in listar_areas()]
            self.registros_oficios = self._consultar_oficios()
        except (
            ConnectionError, PermissionError, RuntimeError, ValueError,
        ) as error:
            messagebox.showerror('Reportes', str(error), parent=self)
            return
        self.mostrar()

    def _filtrar_busqueda(self, evento):
        if evento is not None:
            self.mostrar()

    def _consultar_oficios(self):
        if self.alcance == 'dashboard':
            return listar_oficios_dashboard(self.usuario_email)
        por_id = {}
        for registro in listar_oficios_area(self.usuario_email):
            id_oficio = registro['id_oficio']
            if id_oficio not in por_id:
                por_id[id_oficio] = dict(registro)
                por_id[id_oficio]['_areas'] = set()
            por_id[id_oficio]['_areas'].update(
                area.strip()
                for area in str(registro.get('area') or '').split(',')
                if area.strip()
            )
        unicos = []
        for registro in por_id.values():
            registro['area'] = ', '.join(
                sorted(registro.pop('_areas'), key=str.casefold)
            )
            unicos.append(registro)
        return unicos

    def mostrar(self):
        for widget in self.lista.winfo_children():
            widget.destroy()
        palabras = self.search_entry.get().casefold().split()
        visibles = [
            (numero, reporte)
            for numero, reporte in reversed(
                list(enumerate(self.reportes_creados, 1))
            )
            if all(
                palabra in (
                    f"reporte {numero} {reporte['autor']} {reporte['estado']} "
                    f"{reporte['areas']}"
                ).casefold()
                for palabra in palabras
            )
        ]
        if not visibles:
            texto = (
                'No hay reportes que coincidan con la búsqueda.'
                if self.reportes_creados
                else 'Aún no has generado reportes.'
            )
            label(self.lista, texto, 13, MUTED).pack(anchor='w', pady=16)
        for numero, reporte in visibles:
            self.tarjeta(numero, reporte, expandido=numero == len(self.reportes_creados))

    def tarjeta(self, numero, reporte, *, expandido):
        panel = card(self.lista)
        panel.pack(fill='x', pady=(0, 9))
        detalle = ctk.CTkFrame(panel, fg_color=BG, corner_radius=10)
        titulo = f'Reporte {numero}'

        def alternar():
            if detalle.winfo_manager():
                detalle.pack_forget()
                cabecera.configure(text=titulo + '   ▾')
            else:
                detalle.pack(fill='x', padx=12, pady=(0, 12))
                cabecera.configure(text=titulo + '   ▴')

        cabecera = button(
            panel, titulo + '   ▾', alternar, anchor='w', border_width=0,
        )
        cabecera.pack(fill='x', padx=12, pady=6)
        button(
            detalle, 'Abrir ZIP',
            lambda ruta=reporte['ruta']: self.abrir_zip(ruta),
            primary=True, width=146,
        ).pack(side='right', padx=16, pady=14)
        datos = (
            ('Periodo', f"{reporte['inicio']} a {reporte['fin']}"),
            ('Estado', reporte['estado']),
            ('Áreas', reporte['areas']),
            ('Oficios', str(reporte['cantidad'])),
            ('Archivos en ZIP', str(reporte['archivos'])),
            ('Generado', reporte['creado']),
            ('Autor', reporte['autor']),
        )
        for campo, valor in datos:
            label(
                detalle, f'{campo} · {valor}', 12, TEXT,
                wraplength=650, justify='left',
            ).pack(anchor='w', padx=16, pady=3)
        if expandido:
            alternar()

    def abrir_zip(self, ruta):
        try:
            os.startfile(str(ruta))
        except (OSError, RuntimeError) as error:
            messagebox.showerror(
                'Abrir ZIP', f'No se pudo abrir el archivo ZIP: {error}',
                parent=self,
            )

    def formulario(self):
        ventana = ctk.CTkToplevel(self)
        ventana.title('Crear reporte')
        ventana.transient(self.winfo_toplevel())
        ventana.geometry('620x520')
        formulario = ctk.CTkScrollableFrame(ventana, fg_color=BG)
        formulario.pack(fill='both', expand=True, padx=12, pady=(12, 0))
        label(formulario, 'Crear reporte', 24, TEXT, True).pack(
            anchor='w', pady=(4, 12),
        )
        fechas = ctk.CTkFrame(formulario, fg_color='transparent')
        fechas.pack(fill='x', pady=(0, 14))
        hoy = date.today()
        campos = []
        for titulo, valor in (
            ('Fecha de inicio', hoy.replace(day=1)),
            ('Fecha de fin', hoy),
        ):
            grupo = ctk.CTkFrame(fechas, fg_color='transparent')
            grupo.pack(side='left', fill='x', expand=True, padx=(0, 8))
            label(grupo, titulo, 12, TEXT, True).pack(anchor='w')
            campo = entry(grupo, width=124, height=38, state='normal')
            campo.insert(0, valor.isoformat())
            campo.configure(state='disabled')
            campo.pack(side='left', fill='x', expand=True, padx=(0, 4))
            button(
                grupo, 'Calendario',
                lambda c=campo: elegir_fecha(ventana, c),
                width=84, height=38,
            ).pack(side='left')
            campos.append(campo)

        filtros = ctk.CTkFrame(formulario, fg_color='transparent')
        filtros.pack(fill='x')
        filtros.grid_columnconfigure(1, weight=1)
        grupo_estado = ctk.CTkFrame(filtros, fg_color='transparent')
        grupo_estado.grid(row=0, column=0, sticky='nw', padx=(0, 16))
        label(grupo_estado, 'Estado', 12, TEXT, True).pack(anchor='w')
        estados = list(dict.fromkeys([
            *ESTADOS_COMUNES,
            *(
                str(registro.get('estado') or 'Sin estado').strip()
                for registro in self.registros_oficios
            ),
        ]))
        estado = select(grupo_estado, [TODOS, *estados], width=175)
        estado.pack(anchor='w')

        grupo_areas = ctk.CTkFrame(filtros, fg_color='transparent')
        grupo_areas.grid(row=0, column=1, sticky='ew')
        label(grupo_areas, 'Áreas', 12, TEXT, True).pack(anchor='w')
        filas = ctk.CTkFrame(grupo_areas, fg_color='transparent')
        filas.pack(fill='x')
        controles = []
        agregar_area = button(
            grupo_areas, '+ Agregar área', width=130,
            fg_color=PINK, text_color=ACCENT,
        )
        agregar_area.pack(anchor='w', pady=6)

        def actualizar_opciones():
            for indice, control in enumerate(controles):
                if indice == 0:
                    opciones = [TODAS, *self.areas]
                else:
                    usadas = {
                        otro.get()
                        for posicion, otro in enumerate(controles)
                        if posicion != indice
                    }
                    opciones = [area for area in self.areas if area not in usadas]
                    if control.get() not in opciones and opciones:
                        control.set(opciones[0])
                control.configure(values=opciones)
            agregar_area.configure(
                state='normal'
                if len(controles) < len(self.areas)
                else 'disabled'
            )

        def agregar():
            if controles and controles[0].get() == TODAS and self.areas:
                controles[0].set(self.areas[0])
            usadas = {control.get() for control in controles}
            disponibles = [
                area for area in self.areas if area not in usadas
            ]
            if controles and not disponibles:
                return
            fila = ctk.CTkFrame(filas, fg_color='transparent')
            fila.pack(fill='x', pady=(0, 5))
            if not controles and not self.areas:
                control = select(fila, [TODAS], width=225)
            elif not controles:
                control = select(fila, [TODAS, *self.areas], width=225)
            else:
                control = select(fila, disponibles, width=225)
                control.set(disponibles[0])
            controles.append(control)

            def cambiar_area(valor):
                if valor == TODAS or valor in self.areas:
                    actualizar_opciones()

            control.configure(command=cambiar_area)
            control.pack(side='left', fill='x', expand=True)
            if len(controles) > 1:
                def quitar(control=control, fila=fila):
                    controles.remove(control)
                    fila.destroy()
                    actualizar_opciones()

                button(
                    fila, 'Quitar', quitar, width=75, height=34,
                ).pack(side='right', padx=(8, 0))
            actualizar_opciones()

        agregar_area.configure(command=agregar)
        agregar()

        def crear():
            try:
                inicio, fin = (
                    date.fromisoformat(campo.get().strip())
                    for campo in campos
                )
                if fin < inicio:
                    raise ValueError(
                        'La fecha de fin debe ser igual o posterior a la de inicio.'
                    )
                seleccionadas = [control.get() for control in controles]
                areas_filtro = (
                    [] if TODAS in seleccionadas
                    else list(dict.fromkeys(seleccionadas))
                )
                registros = filtrar_registros(
                    self._consultar_oficios(), inicio, fin, estado.get(),
                    areas_filtro,
                )
                if not registros:
                    messagebox.showinfo(
                        'Sin oficios',
                        'No hay oficios que coincidan con los filtros seleccionados.',
                        parent=ventana,
                    )
                    return
                destino = filedialog.asksaveasfilename(
                    parent=ventana,
                    title='Guardar ZIP de oficios',
                    initialfile=f'oficios_{datetime.now():%Y%m%d_%H%M}.zip',
                    defaultextension='.zip',
                    filetypes=[('Archivo ZIP', '*.zip')],
                )
                if not destino:
                    return
                areas_texto = ', '.join(areas_filtro) or TODAS
                ruta, cantidad_archivos = generar_zip_oficios(
                    destino, registros, self.usuario_email,
                    validar_area=self.alcance == 'enviados',
                )
            except (ConnectionError, OSError, RuntimeError, ValueError) as error:
                messagebox.showerror('Crear reporte', str(error), parent=ventana)
                return

            self.reportes_creados.append({
                'inicio': inicio.strftime('%d/%m/%Y'),
                'fin': fin.strftime('%d/%m/%Y'),
                'estado': estado.get(),
                'areas': areas_texto,
                'cantidad': len(registros),
                'archivos': cantidad_archivos,
                'creado': datetime.now().strftime('%d/%m/%Y %H:%M'),
                'autor': self.usuario,
                'ruta': ruta,
            })
            ventana.destroy()
            self.search_entry.delete(0, 'end')
            self.mostrar()
            messagebox.showinfo(
                'ZIP creado',
                f'Se guardó el ZIP con {len(registros)} oficio(s) y '
                f'{cantidad_archivos} archivo(s):\n{ruta}',
                parent=self,
            )

        footer = ctk.CTkFrame(ventana, fg_color='transparent')
        footer.pack(fill='x', padx=20, pady=14)
        button(
            footer, 'Crear reporte', crear, primary=True, width=145,
        ).pack(side='right')
        button(
            footer, 'Cancelar', ventana.destroy, width=100,
        ).pack(side='right', padx=8)
        ventana.wait_visibility()
        ventana.grab_set()
