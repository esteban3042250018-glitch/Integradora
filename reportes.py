
import csv
import calendar
from datetime import datetime, date
from tkinter import filedialog, messagebox

import customtkinter as ctk

from screen import Screen
from ui_helpers import (
    ACCENT, BLUE, GREEN, LINE, MUTED,
    PINK, SOFT, TEXT, WHITE, WINE
)


# =========================================================
# PALETA DE COLORES
# =========================================================

BG_CARD = "#FFFFFF"
BG_PAGE = "#F5F6FA"
BG_INPUT = "#F8F8FB"
BG_SOFT_PINK = "#FFF0F5"
BORDER = "#E8E5EB"
DARK_WINE = "#681D3D"
PURPLE = "#7851A9"
SUCCESS = "#16865B"
TEXT_DARK = "#292633"


# =========================================================
# DATOS DE PRUEBA
# =========================================================

DOCUMENTOS = [
    {
        "folio": "REC-1048",
        "asunto": "Solicitud de ampliación presupuestal",
        "area": "Dirección Administrativa",
        "tipo": "Recibido",
        "estado": "Por asignar",
        "fecha": "2026-11-25"
    },
    {
        "folio": "REC-1047",
        "asunto": "Invitación a sesión del Comité Técnico",
        "area": "Secretaría Particular",
        "tipo": "Recibido",
        "estado": "En proceso",
        "fecha": "2026-11-24"
    },
    {
        "folio": "ENV-0831",
        "asunto": "Respuesta al oficio DGA/229/2026",
        "area": "Dirección General",
        "tipo": "Enviado",
        "estado": "Atendido",
        "fecha": "2026-11-23"
    },
    {
        "folio": "REC-1046",
        "asunto": "Actualización del padrón de proveedores",
        "area": "Adquisiciones",
        "tipo": "Recibido",
        "estado": "En proceso",
        "fecha": "2026-11-22"
    },
    {
        "folio": "REC-1045",
        "asunto": "Informe trimestral de actividades",
        "area": "Dirección General",
        "tipo": "Recibido",
        "estado": "Archivado",
        "fecha": "2026-11-20"
    },
    {
        "folio": "ENV-0830",
        "asunto": "Confirmación de mesa interinstitucional",
        "area": "Enlace de Vinculación",
        "tipo": "Enviado",
        "estado": "Atendido",
        "fecha": "2026-11-18"
    },
    {
        "folio": "REC-1044",
        "asunto": "Solicitud de mantenimiento de equipo",
        "area": "Dirección Administrativa",
        "tipo": "Recibido",
        "estado": "Registrado",
        "fecha": "2026-11-15"
    },
    {
        "folio": "ENV-0829",
        "asunto": "Entrega de informe mensual",
        "area": "Secretaría Particular",
        "tipo": "Enviado",
        "estado": "Atendido",
        "fecha": "2026-11-12"
    }
]


ESTADOS = [
    "Registrado",
    "Por asignar",
    "En proceso",
    "Atendido",
    "Archivado"
]

AREAS = [
    "Todas",
    "Dirección Administrativa",
    "Secretaría Particular",
    "Dirección General",
    "Adquisiciones",
    "Enlace de Vinculación"
]

MESES = [
    "Enero", "Febrero", "Marzo", "Abril",
    "Mayo", "Junio", "Julio", "Agosto",
    "Septiembre", "Octubre", "Noviembre", "Diciembre"
]


# =========================================================
# PANTALLA DE REPORTES
# =========================================================

class ReportesScreen(Screen):

    title = "Reportes | Halcones Dev"
    nav_key = "Reportes"
    scrollable = True
    show_cut = False

    def build(self):

        self.resultados = DOCUMENTOS.copy()
        self.status_vars = {}
        self.calendario_popup = None

        self.crear_encabezado()
        self.crear_panel_principal()

    # =====================================================
    # ENCABEZADO
    # =====================================================

    def crear_encabezado(self):

        header = ctk.CTkFrame(
            self.body,
            fg_color="transparent"
        )

        header.pack(
            fill="x",
            padx=32,
            pady=(25, 20)
        )

        titulo_frame = ctk.CTkFrame(
            header,
            fg_color="transparent"
        )

        titulo_frame.pack(side="left")

        ctk.CTkLabel(
            titulo_frame,
            text="REPORTES",
            font=("Segoe UI", 30, "bold"),
            text_color=DARK_WINE
        ).pack(anchor="w")

        ctk.CTkLabel(
            titulo_frame,
            text="Genera y descarga reportes de la correspondencia institucional",
            font=("Segoe UI", 12),
            text_color=MUTED
        ).pack(anchor="w", pady=(5, 0))

    # =====================================================
    # PANEL PRINCIPAL
    # =====================================================

    def crear_panel_principal(self):

        self.panel = ctk.CTkFrame(
            self.body,
            fg_color=BG_CARD,
            corner_radius=18,
            border_width=1,
            border_color=BORDER
        )

        self.panel.pack(
            fill="both",
            expand=True,
            padx=32,
            pady=(0, 18)
        )

        contenido = ctk.CTkFrame(
            self.panel,
            fg_color="transparent"
        )

        contenido.pack(
            fill="both",
            expand=True,
            padx=30,
            pady=25
        )

        self.crear_titulo_panel(contenido)
        self.crear_fechas(contenido)
        self.crear_filtros(contenido)
        self.crear_resumen(contenido)
        self.crear_boton_descarga(contenido)

    # =====================================================
    # TÍTULO DEL PANEL
    # =====================================================

    def crear_titulo_panel(self, parent):

        encabezado = ctk.CTkFrame(
            parent,
            fg_color="transparent"
        )

        encabezado.pack(
            fill="x",
            pady=(0, 20)
        )

        ctk.CTkLabel(
            encabezado,
            text="Configuración del reporte",
            font=("Segoe UI", 19, "bold"),
            text_color=TEXT_DARK
        ).pack(anchor="w")

        ctk.CTkLabel(
            encabezado,
            text="Personaliza los criterios para consultar la información.",
            font=("Segoe UI", 12),
            text_color=MUTED
        ).pack(anchor="w", pady=(5, 0))

        ctk.CTkFrame(
            parent,
            height=1,
            fg_color=BORDER
        ).pack(fill="x", pady=(0, 20))

    # =====================================================
    # FECHAS
    # =====================================================

    def crear_fechas(self, parent):

        fechas = ctk.CTkFrame(
            parent,
            fg_color="transparent"
        )

        fechas.pack(
            fill="x",
            pady=(0, 24)
        )

        fechas.grid_columnconfigure(0, weight=1)
        fechas.grid_columnconfigure(1, weight=1)

        self.fecha_inicio = self.crear_campo_fecha(
            fechas,
            "FECHA DE INICIO",
            "Selecciona o escribe una fecha",
            0
        )

        self.fecha_fin = self.crear_campo_fecha(
            fechas,
            "FECHA DE FIN",
            "Selecciona o escribe una fecha",
            1
        )

    def crear_campo_fecha(
        self,
        parent,
        titulo,
        placeholder,
        columna
    ):

        contenedor = ctk.CTkFrame(
            parent,
            fg_color="transparent"
        )

        contenedor.grid(
            row=0,
            column=columna,
            sticky="ew",
            padx=(0, 12) if columna == 0 else (12, 0)
        )

        ctk.CTkLabel(
            contenedor,
            text=titulo,
            font=("Segoe UI", 10, "bold"),
            text_color=DARK_WINE
        ).pack(anchor="w", pady=(0, 9))

        campo = ctk.CTkFrame(
            contenedor,
            fg_color=BG_INPUT,
            corner_radius=11,
            border_width=1,
            border_color=BORDER,
            height=48
        )

        campo.pack(fill="x")
        campo.pack_propagate(False)

        entrada = ctk.CTkEntry(
            campo,
            placeholder_text=placeholder,
            height=42,
            border_width=0,
            fg_color="transparent",
            text_color=TEXT_DARK,
            placeholder_text_color="#A6A2AD",
            font=("Segoe UI", 12)
        )

        entrada.pack(
            side="left",
            fill="both",
            expand=True,
            padx=(13, 0),
            pady=3
        )

        boton_calendario = ctk.CTkButton(
            campo,
            text="📅",
            width=43,
            height=38,
            corner_radius=9,
            fg_color=BG_SOFT_PINK,
            hover_color=PINK,
            text_color=DARK_WINE,
            font=("Segoe UI", 22, "bold"),
            command=lambda: self.abrir_calendario(entrada)
        )

        boton_calendario.pack(
            side="right",
            padx=5,
            pady=4
        )

        return entrada

    # =====================================================
    # CALENDARIO
    # =====================================================

    def abrir_calendario(self, entrada):

        if self.calendario_popup is not None:
            try:
                if self.calendario_popup.winfo_exists():
                    self.calendario_popup.destroy()
            except Exception:
                pass

        fecha_actual = date.today()
        texto = entrada.get().strip()

        if texto:
            try:
                fecha_actual = datetime.strptime(
                    texto,
                    "%Y-%m-%d"
                ).date()
            except ValueError:
                pass

        popup = ctk.CTkToplevel(
            self.winfo_toplevel()
        )

        self.calendario_popup = popup

        popup.title("Seleccionar fecha")
        popup.geometry("330x375")
        popup.resizable(False, False)
        popup.configure(fg_color=BG_CARD)
        popup.transient(self.winfo_toplevel())
        popup.grab_set()

        popup.update_idletasks()

        ancho = 330
        alto = 375

        x = entrada.winfo_rootx()-50
        y = entrada.winfo_rooty() + entrada.winfo_height() + 5

        pantalla_ancho = popup.winfo_screenwidth()
        pantalla_alto = popup.winfo_screenheight()

        if x + ancho > pantalla_ancho:
            x = pantalla_ancho - ancho - 10

        if y + alto > pantalla_alto:
            y = entrada.winfo_rooty() - alto - 5

        popup.geometry(
            f"{ancho}x{alto}+{x}+{y}"
        )

        self.fecha_calendario = fecha_actual

        encabezado = ctk.CTkFrame(
            popup,
            fg_color="transparent"
        )

        encabezado.pack(
            fill="x",
            padx=17,
            pady=(17, 12)
        )

        ctk.CTkButton(
            encabezado,
            text="‹",
            width=36,
            height=34,
            corner_radius=9,
            fg_color=BG_SOFT_PINK,
            hover_color=PINK,
            text_color=DARK_WINE,
            font=("Segoe UI", 21, "bold"),
            command=lambda: self.cambiar_mes(-1)
        ).pack(side="left")

        self.mes_label = ctk.CTkLabel(
            encabezado,
            text="",
            font=("Segoe UI", 16, "bold"),
            text_color=DARK_WINE
        )

        self.mes_label.pack(
            side="left",
            expand=True
        )

        ctk.CTkButton(
            encabezado,
            text="›",
            width=36,
            height=34,
            corner_radius=9,
            fg_color=BG_SOFT_PINK,
            hover_color=PINK,
            text_color=DARK_WINE,
            font=("Segoe UI", 21, "bold"),
            command=lambda: self.cambiar_mes(1)
        ).pack(side="right")

        self.calendario_contenido = ctk.CTkFrame(
            popup,
            fg_color="transparent"
        )

        self.calendario_contenido.pack(
            fill="both",
            expand=True,
            padx=12,
            pady=(0, 5)
        )

        pie = ctk.CTkFrame(
            popup,
            fg_color="transparent"
        )

        pie.pack(
            fill="x",
            padx=17,
            pady=(5, 14)
        )

        ctk.CTkButton(
            pie,
            text="Hoy",
            width=95,
            height=34,
            corner_radius=9,
            fg_color=BG_SOFT_PINK,
            hover_color=PINK,
            text_color=DARK_WINE,
            font=("Segoe UI", 11, "bold"),
            command=lambda: self.seleccionar_fecha(
                date.today(),
                entrada
            )
        ).pack(side="left")

        ctk.CTkButton(
            pie,
            text="Cancelar",
            width=95,
            height=34,
            corner_radius=9,
            fg_color=DARK_WINE,
            hover_color=WINE,
            text_color=WHITE,
            font=("Segoe UI", 11, "bold"),
            command=popup.destroy
        ).pack(side="right")

        self.dibujar_calendario(entrada)

    def cambiar_mes(self, cambio):

        mes = self.fecha_calendario.month + cambio
        anio = self.fecha_calendario.year

        if mes < 1:
            mes = 12
            anio -= 1

        elif mes > 12:
            mes = 1
            anio += 1

        self.fecha_calendario = date(
            anio,
            mes,
            1
        )

        self.dibujar_calendario(
            self.entrada_calendario
        )

    def dibujar_calendario(self, entrada):

        self.entrada_calendario = entrada

        for widget in self.calendario_contenido.winfo_children():
            widget.destroy()

        mes = self.fecha_calendario.month
        anio = self.fecha_calendario.year

        self.mes_label.configure(
            text=f"{MESES[mes - 1]} {anio}"
        )

        dias_semana = [
            "L", "M", "M", "J", "V", "S", "D"
        ]

        for columna, dia in enumerate(dias_semana):

            ctk.CTkLabel(
                self.calendario_contenido,
                text=dia,
                font=("Segoe UI", 11, "bold"),
                text_color=MUTED
            ).grid(
                row=0,
                column=columna,
                padx=3,
                pady=7
            )

        calendario = calendar.monthcalendar(
            anio,
            mes
        )

        for fila, semana in enumerate(
            calendario,
            start=1
        ):

            for columna, numero in enumerate(semana):

                if numero == 0:
                    continue

                fecha = date(
                    anio,
                    mes,
                    numero
                )

                hoy = fecha == date.today()
                seleccionado = fecha == self.fecha_calendario

                if seleccionado:
                    color = DARK_WINE
                    hover = WINE
                    color_texto = WHITE

                elif hoy:
                    color = BG_SOFT_PINK
                    hover = PINK
                    color_texto = DARK_WINE

                else:
                    color = "transparent"
                    hover = BG_INPUT
                    color_texto = TEXT_DARK

                ctk.CTkButton(
                    self.calendario_contenido,
                    text=str(numero),
                    width=36,
                    height=34,
                    corner_radius=9,
                    fg_color=color,
                    hover_color=hover,
                    text_color=color_texto,
                    font=("Segoe UI", 11, "bold"),
                    command=lambda f=fecha: self.seleccionar_fecha(
                        f,
                        entrada
                    )
                ).grid(
                    row=fila,
                    column=columna,
                    padx=3,
                    pady=3
                )

    def seleccionar_fecha(self, fecha, entrada):

        entrada.delete(0, "end")

        entrada.insert(
            0,
            fecha.strftime("%Y-%m-%d")
        )

        if self.calendario_popup is not None:
            self.calendario_popup.destroy()
            self.calendario_popup = None

        self.aplicar_filtros()

    # =====================================================
    # FILTROS
    # =====================================================

    def crear_filtros(self, parent):

        filtros = ctk.CTkFrame(
            parent,
            fg_color="transparent"
        )

        filtros.pack(
            fill="x",
            pady=(0, 20)
        )

        filtros.grid_columnconfigure(0, weight=1)
        filtros.grid_columnconfigure(1, weight=1)

        self.crear_filtro_estado(filtros)
        self.crear_filtro_area(filtros)

    # =====================================================
    # FILTRO DE ESTADO
    # =====================================================

    def crear_filtro_estado(self, parent):

        contenedor = ctk.CTkFrame(
            parent,
            fg_color="transparent"
        )

        contenedor.grid(
            row=0,
            column=0,
            sticky="nsew",
            padx=(0, 12)
        )

        ctk.CTkLabel(
            contenedor,
            text="ESTADO DEL DOCUMENTO",
            font=("Segoe UI", 10, "bold"),
            text_color=DARK_WINE
        ).pack(
            anchor="w",
            pady=(0, 9)
        )

        self.estado_panel = ctk.CTkFrame(
            contenedor,
            fg_color=BG_INPUT,
            corner_radius=12,
            border_width=1,
            border_color=BORDER
        )

        self.estado_panel.pack(
            fill="both",
            expand=True
        )

        for estado in ESTADOS:

            variable = ctk.BooleanVar(value=False)
            self.status_vars[estado] = variable

            fila = ctk.CTkFrame(
                self.estado_panel,
                fg_color="transparent"
            )

            fila.pack(
                fill="x",
                padx=14,
                pady=3
            )

            ctk.CTkCheckBox(
                fila,
                text=estado,
                variable=variable,
                font=("Segoe UI", 12),
                text_color=TEXT_DARK,
                fg_color=DARK_WINE,
                hover_color=WINE,
                border_color="#C9C2CC",
                checkbox_width=18,
                checkbox_height=18,
                command=self.aplicar_filtros
            ).pack(
                anchor="w",
                pady=4
            )

    # =====================================================
    # FILTRO DE ÁREA
    # =====================================================

    def crear_filtro_area(self, parent):

        contenedor = ctk.CTkFrame(
            parent,
            fg_color="transparent"
        )

        contenedor.grid(
            row=0,
            column=1,
            sticky="nsew",
            padx=(12, 0)
        )

        ctk.CTkLabel(
            contenedor,
            text="ÁREA RESPONSABLE",
            font=("Segoe UI", 10, "bold"),
            text_color=DARK_WINE
        ).pack(
            anchor="w",
            pady=(0, 9)
        )

        tarjeta = ctk.CTkFrame(
            contenedor,
            fg_color=BG_INPUT,
            corner_radius=12,
            border_width=1,
            border_color=BORDER
        )

        tarjeta.pack(
            fill="x",
            pady=(0, 13)
        )

        self.area_var = ctk.StringVar(
            value="Todas"
        )

        self.area_menu = ctk.CTkOptionMenu(
            tarjeta,
            values=AREAS,
            variable=self.area_var,
            height=44,
            corner_radius=9,
            fg_color=BG_CARD,
            button_color=DARK_WINE,
            button_hover_color=WINE,
            text_color=TEXT_DARK,
            dropdown_fg_color=BG_CARD,
            dropdown_text_color=TEXT_DARK,
            dropdown_hover_color=BG_SOFT_PINK,
            font=("Segoe UI", 12),
            command=lambda _: self.aplicar_filtros()
        )

        self.area_menu.pack(
            fill="x",
            padx=9,
            pady=9
        )

        ayuda = ctk.CTkFrame(
            contenedor,
            fg_color=BG_SOFT_PINK,
            corner_radius=12
        )

        ayuda.pack(
            fill="x",
            pady=(5, 0)
        )

        ctk.CTkLabel(
            ayuda,
            text="✦  CONSEJO",
            font=("Segoe UI", 10, "bold"),
            text_color=DARK_WINE
        ).pack(
            anchor="w",
            padx=14,
            pady=(11, 4)
        )

        ctk.CTkLabel(
            ayuda,
            text="Combina fechas, estados y áreas para obtener resultados más específicos.",
            font=("Segoe UI", 11),
            text_color=TEXT_DARK,
            wraplength=240,
            justify="left"
        ).pack(
            anchor="w",
            padx=14,
            pady=(0, 12)
        )

    # =====================================================
    # RESUMEN DE RESULTADOS
    # =====================================================

    def crear_resumen(self, parent):

        resumen = ctk.CTkFrame(
            parent,
            fg_color=BG_SOFT_PINK,
            corner_radius=12,
            border_width=1,
            border_color="#F1DCE6"
        )

        resumen.pack(
            fill="x",
            pady=(0, 20)
        )

        interior = ctk.CTkFrame(
            resumen,
            fg_color="transparent"
        )

        interior.pack(
            fill="x",
            padx=17,
            pady=13
        )

        ctk.CTkLabel(
            interior,
            text="DOCUMENTOS ENCONTRADOS",
            font=("Segoe UI", 11, "bold"),
            text_color=DARK_WINE
        ).pack(side="left")

        self.resultado_label = ctk.CTkLabel(
            interior,
            text=str(len(self.resultados)),
            font=("Segoe UI", 22, "bold"),
            text_color=DARK_WINE
        )

        self.resultado_label.pack(side="right")

    # =====================================================
    # BOTONES
    # =====================================================

    def crear_boton_descarga(self, parent):

        botones = ctk.CTkFrame(
            parent,
            fg_color="transparent"
        )

        botones.pack(
            fill="x",
            pady=(0, 3)
        )

        ctk.CTkButton(
            botones,
            text="↺   Limpiar filtros",
            width=155,
            height=45,
            corner_radius=10,
            fg_color=BG_INPUT,
            hover_color="#E9E6ED",
            border_width=1,
            border_color=BORDER,
            text_color=TEXT_DARK,
            font=("Segoe UI", 12, "bold"),
            command=self.limpiar_filtros
        ).pack(side="left")

        ctk.CTkButton(
            botones,
            text="↓   DESCARGAR REPORTE",
            width=235,
            height=46,
            corner_radius=10,
            fg_color=DARK_WINE,
            hover_color=WINE,
            text_color=WHITE,
            font=("Segoe UI", 12, "bold"),
            command=self.descargar_reporte
        ).pack(side="right")

    # =====================================================
    # APLICAR FILTROS
    # =====================================================

    def aplicar_filtros(self):

        inicio_texto = self.fecha_inicio.get().strip()
        fin_texto = self.fecha_fin.get().strip()

        inicio = None
        fin = None

        try:

            if inicio_texto:
                inicio = datetime.strptime(
                    inicio_texto,
                    "%Y-%m-%d"
                ).date()

            if fin_texto:
                fin = datetime.strptime(
                    fin_texto,
                    "%Y-%m-%d"
                ).date()

            if inicio and fin and inicio > fin:

                messagebox.showwarning(
                    "Fechas incorrectas",
                    "La fecha de inicio no puede ser posterior a la fecha de fin.",
                    parent=self.winfo_toplevel()
                )

                return False

        except ValueError:

            messagebox.showwarning(
                "Formato de fecha",
                "Utiliza el formato AAAA-MM-DD.\nEjemplo: 2026-11-30",
                parent=self.winfo_toplevel()
            )

            return False

        estados_seleccionados = [
            estado
            for estado, variable in self.status_vars.items()
            if variable.get()
        ]

        area = self.area_var.get()

        self.resultados = []

        for documento in DOCUMENTOS:

            fecha = datetime.strptime(
                documento["fecha"],
                "%Y-%m-%d"
            ).date()

            if inicio and fecha < inicio:
                continue

            if fin and fecha > fin:
                continue

            if estados_seleccionados:
                if documento["estado"] not in estados_seleccionados:
                    continue

            if area != "Todas":
                if documento["area"] != area:
                    continue

            self.resultados.append(documento)

        self.resultado_label.configure(
            text=str(len(self.resultados))
        )

        return True

    # =====================================================
    # LIMPIAR FILTROS
    # =====================================================

    def limpiar_filtros(self):

        self.fecha_inicio.delete(0, "end")
        self.fecha_fin.delete(0, "end")

        for variable in self.status_vars.values():
            variable.set(False)

        self.area_var.set("Todas")

        self.resultados = DOCUMENTOS.copy()

        self.resultado_label.configure(
            text=str(len(self.resultados))
        )

    # =====================================================
    # DESCARGAR CSV
    # =====================================================

    def descargar_reporte(self):

        if not self.aplicar_filtros():
            return

        if not self.resultados:

            messagebox.showwarning(
                "Sin resultados",
                "No existen documentos que coincidan con los filtros seleccionados.",
                parent=self.winfo_toplevel()
            )

            return

        ruta = filedialog.asksaveasfilename(
            parent=self.winfo_toplevel(),
            title="Guardar reporte",
            defaultextension=".csv",
            initialfile="Reporte_Correspondencia.csv",
            filetypes=[
                ("Archivo CSV", "*.csv")
            ]
        )

        if not ruta:
            return

        try:

            campos = [
                "folio",
                "asunto",
                "area",
                "tipo",
                "estado",
                "fecha"
            ]

            with open(
                ruta,
                "w",
                newline="",
                encoding="utf-8-sig"
            ) as archivo:

                escritor = csv.DictWriter(
                    archivo,
                    fieldnames=campos
                )

                escritor.writeheader()
                escritor.writerows(self.resultados)

            messagebox.showinfo(
                "Reporte generado",
                f"El reporte se descargó correctamente.\n\nDocumentos exportados: {len(self.resultados)}",
                parent=self.winfo_toplevel()
            )

        except OSError as error:

            messagebox.showerror(
                "Error al descargar",
                f"No se pudo guardar el archivo:\n{error}",
                parent=self.winfo_toplevel()
            )

    # =====================================================
    # NAVEGACIÓN
    # =====================================================

    def on_show(self, **params):
        pass

    def handle_menu(self, name):
        return False
