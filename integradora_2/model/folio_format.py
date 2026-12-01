"""Formato configurable y reserva compartida de folios."""
from datetime import date
import hashlib
import json
import os
from pathlib import Path
import re


DEFAULT_TEMPLATE = 'IPN/CVDRD/{numero}/{ano}'
DEFAULT_DIGITS = 3
DEFAULT_FONT = 'Arial'
DEFAULT_FONT_SIZE = 10
_TOKENS = re.compile(r'\{(numero|año|ano|year)\}', re.IGNORECASE)


def build_configuration(template, digits, font, font_size, year=None):
    template = str(template or '').strip()
    matches = list(_TOKENS.finditer(template))
    number_matches = [
        match for match in matches if match.group(1).lower() == 'numero'
    ]
    year_matches = [
        match for match in matches if match.group(1).lower() != 'numero'
    ]
    if len(number_matches) != 1:
        raise ValueError('El formato debe incluir {numero} exactamente una vez.')
    if len(year_matches) > 1:
        raise ValueError('El formato solo puede incluir un marcador de año.')
    remainder = _TOKENS.sub('', template)
    if '{' in remainder or '}' in remainder:
        raise ValueError('El formato contiene una variable no reconocida.')

    try:
        digits = int(digits)
    except (TypeError, ValueError) as error:
        raise ValueError('La cantidad de dígitos debe ser un entero.') from error
    if not 1 <= digits <= 12:
        raise ValueError('La cantidad de dígitos debe estar entre 1 y 12.')

    # Word admite familias instaladas en Office; no limitar a cinco nombres.
    # Si el campo llega vacío, se conserva la fuente predeterminada.
    font = str(font or DEFAULT_FONT).strip() or DEFAULT_FONT
    try:
        font_size = float(font_size)
    except (TypeError, ValueError) as error:
        raise ValueError('El tamaño de fuente debe ser numérico.') from error
    if not 1 <= font_size <= 100:
        raise ValueError('El tamaño de fuente debe estar entre 1 y 100 puntos.')

    year_text = str(year).strip() if year is not None else ''
    if not year_text:
        year = None
    else:
        try:
            year = int(year_text)
        except (TypeError, ValueError) as error:
            raise ValueError('El año debe ser un entero de cuatro dígitos.') from error
        if not 1000 <= year <= 9999:
            raise ValueError('El año debe estar entre 1000 y 9999.')

    segments = []
    position = 0
    for match in matches:
        if match.start() > position:
            segments.append({
                'tipo': 'texto',
                'valor': template[position:match.start()],
            })
        token = match.group(1).lower()
        segments.append({
            'tipo': 'numero' if token == 'numero' else 'anio',
            'valor': '',
        })
        position = match.end()
    if position < len(template):
        segments.append({'tipo': 'texto', 'valor': template[position:]})

    return {
        'segmentos': segments,
        'digitos': digits,
        'fuente': font,
        'tamano': font_size,
        'anio_folio': year,
    }


def template_from_segments(segments):
    if isinstance(segments, str):
        segments = json.loads(segments)
    if not isinstance(segments, list) or not segments:
        raise ValueError('La configuración de folio no contiene segmentos válidos.')

    parts = []
    number_count = 0
    for segment in segments:
        if not isinstance(segment, dict):
            raise ValueError('La configuración contiene un segmento inválido.')
        kind = str(segment.get('tipo', '')).strip().lower()
        if kind == 'numero':
            number_count += 1
            parts.append('{numero}' + str(segment.get('valor', '')).strip('-'))
        elif kind == 'anio':
            parts.append('{ano}' + str(segment.get('valor', '')).strip('-'))
        elif kind == 'texto':
            value = str(segment.get('valor', ''))
            if value.strip().upper() in {'AÑO', 'ANO', '{ANO}', '{AÑO}'}:
                parts.append('{ano}')
            else:
                parts.append(value.strip('-'))
        else:
            raise ValueError('La configuración contiene un tipo de segmento inválido.')
    if number_count != 1:
        raise ValueError('La configuración debe incluir un segmento numérico.')
    return ''.join(parts)


def _template_visible_from_segments(segments):
    if isinstance(segments, str):
        segments = json.loads(segments)
    parametros = []
    for segment in segments:
        kind = str(segment.get('tipo', '')).strip().lower()
        value = str(segment.get('valor', '')).strip('-')
        if kind == 'numero':
            parametros.append('{numero}')
        elif kind == 'anio':
            parametros.append('{ano}')
        elif kind == 'texto':
            if value.strip().upper() in {'AÑO', 'ANO', '{ANO}', '{AÑO}'}:
                parametros.append('{ano}')
            else:
                parametros.append(value)
    return '-'.join(parametros)


def template_from_editor_segments(segments):
    if not isinstance(segments, list) or not segments:
        raise ValueError('Agrega al menos un cuadro al formato del folio.')
    parts = []
    number_count = 0
    year_count = 0
    for index, segment in enumerate(segments, 1):
        if not isinstance(segment, dict):
            raise ValueError(f'El cuadro {index} no es válido.')
        kind = str(segment.get('tipo', '')).strip().lower()
        value = str(segment.get('valor', '')).strip()
        if kind == 'texto':
            if not value:
                raise ValueError(f'Completa el texto del cuadro {index}.')
            parts.append(value)
        elif kind == 'numero':
            number_count += 1
            parts.append('{numero}' + value)
        elif kind == 'anio':
            year_count += 1
            parts.append('{ano}' + value)
        else:
            raise ValueError(f'El tipo del cuadro {index} no es válido.')
    if number_count != 1:
        raise ValueError('Debe existir exactamente un cuadro numérico.')
    if year_count > 1:
        raise ValueError('Solo puedes agregar un cuadro de año.')
    return ''.join(parts)


def build_configuration_from_editor_segments(segments, digits, font, font_size, year=None):
    """Construye la configuración sin perder la identidad de cada cuadro."""
    if isinstance(segments, str):
        segments = json.loads(segments)
    if not isinstance(segments, list) or not segments:
        raise ValueError('Agrega al menos un cuadro al formato del folio.')

    cleaned = []
    number_count = 0
    year_count = 0
    for index, segment in enumerate(segments, 1):
        if not isinstance(segment, dict):
            raise ValueError(f'El cuadro {index} no es válido.')
        kind = str(segment.get('tipo', '')).strip().lower()
        if kind == 'texto':
            value = str(segment.get('valor', '')).strip()
            if not value:
                raise ValueError(f'Completa el texto del cuadro {index}.')
            cleaned.append({'tipo': 'texto', 'valor': value})
        elif kind == 'numero':
            number_count += 1
            cleaned.append({'tipo': 'numero', 'valor': ''})
        elif kind == 'anio':
            year_count += 1
            cleaned.append({'tipo': 'anio', 'valor': ''})
        else:
            raise ValueError(f'El tipo del cuadro {index} no es válido.')

    if number_count != 1:
        raise ValueError('Debe existir exactamente un cuadro numérico.')
    if year_count > 1:
        raise ValueError('Solo puedes agregar un cuadro de año.')

    # Reutiliza las validaciones existentes de dígitos, fuente, tamaño y año.
    configuration = build_configuration(
        '{numero}', digits, font, font_size, year)
    configuration['segmentos'] = cleaned
    return configuration


def editor_segments_from_configuration(configuration):
    """Conserva cada segmento almacenado como un cuadro independiente."""
    segments = configuration.get('segmentos', [])
    if isinstance(segments, str):
        segments = json.loads(segments)
    return [
        {
            'tipo': str(segment.get('tipo', '')).strip().lower(),
            'valor': str(segment.get('valor', '')).strip('-')
            if str(segment.get('tipo', '')).strip().lower() == 'texto' else '',
        }
        for segment in segments
        if isinstance(segment, dict)
    ]


def configuration_from_row(row):
    if not row:
        raise RuntimeError(
            'No existe el formato de folio en personalizacion. '
            'Ejecuta database\\personalizacion.sql.'
        )
    segments, digits, font, font_size, *year_value = row
    year = year_value[0] if year_value else None
    return build_configuration_from_editor_segments(
        segments, digits, font, font_size, year)


def read_configuration(cursor):
    cursor.execute(
        """
        SELECT segmentos, digitos, fuente_membrete, tamano_membrete,
               anio_folio
        FROM personalizacion.configuracion_formato_folio
        ORDER BY id_configuracion DESC
        LIMIT 1
        """
    )
    return configuration_from_row(cursor.fetchone())


def render_folio(number, configuration, year=None):
    if year is None:
        year = configuration.get('anio_folio') or date.today().year
    template = _template_visible_from_segments(configuration['segmentos'])
    result = []
    position = 0
    for match in _TOKENS.finditer(template):
        result.append(template[position:match.start()])
        token = match.group(1).lower()
        if token == 'numero':
            result.append(str(int(number)).zfill(configuration['digitos']))
        else:
            result.append(str(year))
        position = match.end()
    result.append(template[position:])
    return ''.join(result)


def _folio_pattern(configuration):
    template = _template_visible_from_segments(configuration['segmentos'])
    parts = []
    position = 0
    for match in _TOKENS.finditer(template):
        parts.append(re.escape(template[position:match.start()]))
        if match.group(1).lower() == 'numero':
            parts.append(r'(?P<numero>\d+)')
        else:
            parts.append(r'(?P<anio>\d{4})')
        position = match.end()
    parts.append(re.escape(template[position:]))
    return re.compile(''.join(parts))


def folio_search_pattern(configuration):
    """Compila el formato vigente para localizar folios dentro de asuntos."""
    pattern = _folio_pattern(configuration)
    return re.compile(
        rf'(?<![A-Za-z0-9])(?P<folio>{pattern.pattern})(?![A-Za-z0-9])',
        re.IGNORECASE,
    )


def folio_number(folio, configuration, year=None):
    match = _folio_pattern(configuration).fullmatch(str(folio))
    if not match:
        return None
    folio_year = match.groupdict().get('anio')
    if year is not None and folio_year not in (None, str(year)):
        return None
    return int(match.group('numero'))


def _folios_existentes(cursor):
    cursor.execute(
        """
        SELECT folio FROM correspondencia.oficios_envio WHERE folio IS NOT NULL
        UNION ALL
        SELECT folio FROM correspondencia.borradores WHERE folio IS NOT NULL
        """
    )
    return {str(row[0]) for row in cursor.fetchall()}


def _siguiente_numero(cursor, configuration, existing, max_local=0):
    cursor.execute(
        """
        SELECT siguiente_numero
        FROM personalizacion.configuracion_folios
        ORDER BY id_configuracion DESC
        LIMIT 1
        """
    )
    row = cursor.fetchone()
    number = int(row[0]) if row else 1

    folio_year = configuration.get('anio_folio') or date.today().year
    used = []
    for folio in existing:
        value = folio_number(folio, configuration, str(folio_year))
        if value is not None:
            used.append(value)
    return max(number, int(max_local) + 1, max(used, default=0) + 1)


def reserve_next_folio(cursor, max_local=0):
    cursor.execute('LOCK TABLE personalizacion.configuracion_folios IN SHARE ROW EXCLUSIVE MODE')
    configuration = read_configuration(cursor)
    existing = _folios_existentes(cursor)
    number = _siguiente_numero(cursor, configuration, existing, max_local)

    while True:
        folio = render_folio(number, configuration)
        if folio not in existing:
            break
        number += 1

    cursor.execute(
        """
        INSERT INTO personalizacion.configuracion_folios (siguiente_numero)
        VALUES (%s)
        """,
        (number + 1,),
    )
    return folio


def preview_next_folio(cursor):
    configuration = read_configuration(cursor)
    existing = _folios_existentes(cursor)
    number = _siguiente_numero(cursor, configuration, existing)
    while True:
        folio = render_folio(number, configuration)
        if folio not in existing:
            return folio
        number += 1


def _buscar_archivo_fuente_windows(nombre_fuente, negrita=False):
    """Busca el archivo TTF/OTF de una familia instalada en Windows."""
    if os.name != 'nt':
        return None

    try:
        import winreg
    except ImportError:
        return None

    nombre = re.sub(r'[^a-z0-9]', '', str(nombre_fuente).casefold())
    if not nombre:
        return None

    carpetas = [
        Path(os.environ.get('WINDIR', r'C:\Windows')) / 'Fonts',
        Path(os.environ.get('LOCALAPPDATA', '')) / 'Microsoft' / 'Windows' / 'Fonts',
    ]
    rutas = []
    claves = (
        (winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts'),
        (winreg.HKEY_CURRENT_USER, r'SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts'),
    )

    for hive, ruta_clave in claves:
        try:
            clave = winreg.OpenKey(hive, ruta_clave)
        except OSError:
            continue
        with clave:
            indice = 0
            while True:
                try:
                    etiqueta, archivo, _tipo = winreg.EnumValue(clave, indice)
                except OSError:
                    break
                indice += 1
                etiqueta = re.sub(r'\([^)]*\)', '', etiqueta).strip().casefold()
                etiqueta_limpia = re.sub(r'[^a-z0-9]', '', etiqueta)
                if not etiqueta_limpia.startswith(nombre):
                    continue
                es_negrita = any(palabra in etiqueta for palabra in (
                    'bold', 'negrita', 'demi', 'semibold', 'black'))
                if negrita and not es_negrita:
                    continue
                if not negrita and es_negrita:
                    continue
                archivo = Path(str(archivo))
                posibles = [archivo] if archivo.is_absolute() else [carpeta / archivo for carpeta in carpetas]
                rutas.extend(posibles)

    for ruta in rutas:
        if ruta.is_file() and ruta.suffix.lower() in ('.ttf', '.otf'):
            return ruta

    # Último intento: nombres de archivo sencillos, por si el registro tiene otra forma.
    sufijos = ('-Bold', ' Bold', 'bd') if negrita else ('', '-Regular', ' Regular', 'rg')
    for carpeta in carpetas:
        for sufijo in sufijos:
            for extension in ('.ttf', '.otf'):
                candidato = carpeta / f'{nombre_fuente}{sufijo}{extension}'
                if candidato.is_file():
                    return candidato
    return None


def _registrar_fuente_reportlab(nombre_fuente, negrita=False):
    """Registra en ReportLab una fuente del sistema para usarla en el PDF."""
    archivo = _buscar_archivo_fuente_windows(nombre_fuente, negrita)
    if archivo is None:
        return None

    try:
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont

        clave = f'{nombre_fuente}|{bool(negrita)}'.encode('utf-8')
        alias = 'FuenteOffice_' + hashlib.sha1(clave).hexdigest()[:12]
        if alias not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(alias, str(archivo)))
        return alias
    except Exception:
        return None


def reportlab_font(font, bold=False):
    """Devuelve una fuente PDF instalada; si no existe, usa una alternativa estándar."""
    nombre = str(font or DEFAULT_FONT).strip() or DEFAULT_FONT
    personalizada = _registrar_fuente_reportlab(nombre, bold)
    if personalizada is None and bold:
        personalizada = _registrar_fuente_reportlab(nombre, False)
    if personalizada:
        return personalizada

    base = {
        'arial': 'Helvetica',
        'calibri': 'Helvetica',
        'helvetica': 'Helvetica',
        'times new roman': 'Times',
        'courier new': 'Courier',
    }.get(nombre.casefold(), 'Helvetica')
    if not bold:
        return {
            'Helvetica': 'Helvetica',
            'Times': 'Times-Roman',
            'Courier': 'Courier',
        }[base]
    return {
        'Helvetica': 'Helvetica-Bold',
        'Times': 'Times-Bold',
        'Courier': 'Courier-Bold',
    }[base]

