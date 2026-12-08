"""Lectura de mensajes de Gmail y filtrado por los formatos de folio."""
import base64
from collections import Counter
from datetime import datetime
from email.header import decode_header, make_header
from email.utils import parseaddr
from html.parser import HTMLParser
from io import BytesIO
from pathlib import Path
import zipfile

from decouple import AutoConfig

from controller.app_paths import application_dir, user_data_dir
from model.administracion import obtener_configuraciones_folio
from model.gmail_folio import clasificar_folio_en_texto


CONFIG = AutoConfig(search_path=str(application_dir()))
SCOPES = ['https://www.googleapis.com/auth/gmail.readonly']
TOKEN_FILE = user_data_dir() / 'gmail_token.json'
FULL_MESSAGE_BATCH_SIZE = 20
MAX_GMAIL_ATTACHMENT_BYTES = 25 * 1024 * 1024
_CACHE_ACCOUNT = None
_CACHE_CONFIGURATIONS = None
_RECORD_CACHE = {}


class _HTMLTextParser(HTMLParser):
    BLOCK_TAGS = {
        'address', 'article', 'blockquote', 'br', 'div', 'h1', 'h2', 'h3',
        'h4', 'h5', 'h6', 'li', 'ol', 'p', 'pre', 'section', 'table', 'td',
        'th', 'tr', 'ul',
    }

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.fragments = []
        self._ignored_depth = 0

    def handle_starttag(self, tag, _attrs):
        if tag in {'script', 'style'}:
            self._ignored_depth += 1
        elif tag in self.BLOCK_TAGS:
            self.fragments.append('\n')

    def handle_endtag(self, tag):
        if tag in {'script', 'style'} and self._ignored_depth:
            self._ignored_depth -= 1
        elif tag in self.BLOCK_TAGS:
            self.fragments.append('\n')

    def handle_data(self, data):
        if not self._ignored_depth:
            self.fragments.append(data)


def _client_credentials_file():
    setting = CONFIG(
        'GMAIL_OAUTH_CLIENT_FILE', default='gmail_oauth_client.json').strip()
    path = Path(setting).expanduser()
    if not path.is_absolute():
        path = application_dir() / path
    if not path.is_file():
        raise FileNotFoundError(
            'No se encontró el JSON del cliente OAuth de Gmail: '
            f'{path}. Configura GMAIL_OAUTH_CLIENT_FILE en .env.'
        )
    return path


def _gmail_service():
    try:
        from google.auth.exceptions import GoogleAuthError
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from oauthlib.oauth2.rfc6749.errors import OAuth2Error
        from googleapiclient.discovery import build
    except ImportError as error:
        raise RuntimeError(
            'Faltan las dependencias de Gmail. Ejecuta '
            'python -m pip install -r requirements.txt.'
        ) from error

    credentials_file = _client_credentials_file()
    credentials = None
    if TOKEN_FILE.is_file():
        try:
            credentials = Credentials.from_authorized_user_file(
                str(TOKEN_FILE), SCOPES)
        except (ValueError, KeyError) as error:
            raise RuntimeError(
                f'El token local de Gmail no es válido: {TOKEN_FILE}. '
                'Elimínalo y vuelve a autorizar la cuenta.'
            ) from error

    if credentials and not credentials.has_scopes(SCOPES):
        credentials = None

    if credentials and credentials.expired and credentials.refresh_token:
        try:
            credentials.refresh(Request())
        except (GoogleAuthError, OSError) as error:
            raise RuntimeError(
                'No se pudo renovar el acceso a Gmail. Vuelve a autorizar '
                'la cuenta.'
            ) from error

    if not credentials or not credentials.valid:
        try:
            flow = InstalledAppFlow.from_client_secrets_file(
                str(credentials_file), SCOPES)
            credentials = flow.run_local_server(port=0)
        except (GoogleAuthError, OAuth2Error, OSError, ValueError) as error:
            raise RuntimeError(
                f'No se pudo autorizar la cuenta de Gmail: {error}'
            ) from error

    TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
    TOKEN_FILE.write_text(credentials.to_json(), encoding='utf-8')
    return build('gmail', 'v1', credentials=credentials, cache_discovery=False)


def _decode_part(data):
    if not data:
        return ''
    padding = '=' * (-len(data) % 4)
    decoded = base64.urlsafe_b64decode(data + padding)
    return decoded.decode('utf-8', errors='replace')


def _collect_body_parts(part, plain_parts, html_parts):
    if part.get('filename'):
        return
    mime_type = str(part.get('mimeType') or '').lower()
    data = (part.get('body') or {}).get('data')
    if data and mime_type == 'text/plain':
        plain_parts.append(_decode_part(data))
    elif data and mime_type == 'text/html':
        html_parts.append(_decode_part(data))
    for child in part.get('parts') or ():
        _collect_body_parts(child, plain_parts, html_parts)


def _message_body(payload):
    plain_parts = []
    html_parts = []
    _collect_body_parts(payload or {}, plain_parts, html_parts)
    if plain_parts:
        return '\n'.join(plain_parts)
    if not html_parts:
        return ''
    parser = _HTMLTextParser()
    for part in html_parts:
        parser.feed(part)
    parser.close()
    return ''.join(parser.fragments)


def _message_attachments(payload):
    attachments = []

    def collect(part):
        filename = _decode_header(str(part.get('filename') or '')).strip()
        extension = Path(filename).suffix.casefold()
        body = part.get('body') or {}
        attachment_id = str(body.get('attachmentId') or '')
        inline_data = str(body.get('data') or '')
        if (filename and extension in {'.pdf', '.docx'}
                and (attachment_id or inline_data)):
            try:
                size = int(body.get('size') or 0)
            except (TypeError, ValueError) as error:
                raise RuntimeError(
                    'Gmail devolvió un tamaño de adjunto inválido.'
                ) from error
            attachments.append({
                'filename': filename,
                'extension': extension,
                'mime_type': str(part.get('mimeType') or ''),
                'attachment_id': attachment_id,
                'inline_data': inline_data,
                'size': size,
            })
        for child in part.get('parts') or ():
            collect(child)

    collect(payload or {})
    return attachments


def _decode_header(value):
    try:
        return str(make_header(decode_header(value or '')))
    except (LookupError, UnicodeDecodeError, ValueError):
        return value or ''


def _message_date(message):
    try:
        timestamp = int(message.get('internalDate'))
    except (TypeError, ValueError):
        return '', ''
    received = datetime.fromtimestamp(timestamp / 1000).astimezone()
    return received.strftime('%Y-%m-%d'), received.isoformat()


_ALLOWED_SENDER_EMAIL = 'cvdrdurango@ipn.mx'


def _is_allowed_sender(sender_email):
    return sender_email.strip().casefold() == _ALLOWED_SENDER_EMAIL


def _list_message_ids(service, query=None):
    query = query or f'in:inbox from:{_ALLOWED_SENDER_EMAIL}'
    message_ids = []
    page_token = None
    seen_page_tokens = set()
    while True:
        arguments = {
            'userId': 'me',
            'q': query,
            'maxResults': 500,
        }
        if page_token:
            if page_token in seen_page_tokens:
                raise RuntimeError('Gmail devolvió una página repetida.')
            seen_page_tokens.add(page_token)
            arguments['pageToken'] = page_token
        response = service.users().messages().list(**arguments).execute()
        page = response.get('messages') or []
        if not isinstance(page, list):
            raise RuntimeError('Gmail devolvió una lista de mensajes inválida.')
        message_ids.extend(page)
        page_token = response.get('nextPageToken')
        if not page_token:
            break
    return message_ids


def _filtered_records(service, message_ids, configurations):
    matches = []
    for message_reference in message_ids:
        message_id = str(message_reference.get('id') or '')
        if not message_id:
            continue
        message = service.users().messages().get(
            userId='me', id=message_id, format='full').execute()
        payload = message.get('payload') or {}
        headers = {
            str(header.get('name') or '').casefold():
            _decode_header(str(header.get('value') or ''))
            for header in payload.get('headers') or ()
        }
        subject = headers.get('subject') or 'Sin asunto'
        raw_sender = headers.get('from') or ''
        sender_name, sender_email = parseaddr(raw_sender)
        sender_name = sender_name.strip()
        sender_email = sender_email.strip()
        if not _is_allowed_sender(sender_email):
            continue
        sender = sender_name or sender_email or 'Desconocido'
        body = _message_body(payload)
        folio, registrado = clasificar_folio_en_texto(
            f'{subject}\n{body}', configurations)
        if not folio:
            continue
        date_label, received_at = _message_date(message)
        labels = set(message.get('labelIds') or ())
        matches.append({
            'folio': folio,
            'subject': subject,
            'sender': sender,
            'sender_email': sender_email,
            'date': date_label,
            'received_at': received_at,
            'unread': 'UNREAD' in labels,
            'message_id': message_id,
            'registered': registrado,
        })

    counts = Counter(match['folio'].casefold() for match in matches)
    matches.sort(
        key=lambda match: (
            match['registered'], match['received_at']),
        reverse=True,
    )
    records = []
    for match in matches:
        sender = match['sender']
        initials = ''.join(word[0].upper() for word in sender.split()[:2]) or 'G'
        count = counts[match['folio'].casefold()]
        records.append((
            match['folio'],
            'RECIBIDA',
            match['subject'],
            sender,
            'Bandeja de Entrada',
            'Normal',
            initials,
            'Sin asignar',
            'No leído' if match['unread'] else 'Recibido',
            match['date'],
            'Posible folio repetido' if count > 1 else '',
            str(count),
            match['received_at'],
            match['sender_email'],
            match['message_id'],
            match['registered'],
        ))
    return records


def _configuration_signature(configurations):
    return (
        CONFIG('CVDR_FOLIO_REGEX', default='').strip(),
        tuple(
            tuple(
                (segment['tipo'], segment['valor'])
                for segment in configuration['segmentos']
            )
            for configuration in configurations
        )
    )


def _expected_gmail_account():
    expected_account = CONFIG(
        'GMAIL_ACCOUNT_EMAIL', default='').strip().casefold()
    if not expected_account:
        raise RuntimeError(
            'Configura GMAIL_ACCOUNT_EMAIL en .env con la cuenta única '
            'que se consultará.'
        )
    return expected_account


def _validate_gmail_account(service, expected_account):
    account = _CACHE_ACCOUNT
    if account is None:
        profile = service.users().getProfile(userId='me').execute()
        account = str(profile.get('emailAddress') or '').strip().casefold()
        if not account:
            raise RuntimeError('Gmail no devolvió la dirección de la cuenta.')
        if account != expected_account:
            raise RuntimeError(
                'La cuenta autorizada en Google no coincide con '
                f'GMAIL_ACCOUNT_EMAIL ({expected_account}). '
                f'Elimina {TOKEN_FILE} y vuelve a autorizar la cuenta correcta.'
            )
    return account


def _gmail_http_error(error, action):
    status = getattr(getattr(error, 'resp', None), 'status', None)
    details = str(error).casefold()
    if status in (403, 429) and (
            'quota' in details or 'rate limit' in details
            or 'units per minute' in details):
        return RuntimeError(
            'Gmail alcanzó el límite de consultas por minuto. '
            f'Intenta {action} más tarde.'
        )
    if status in (401, 403):
        return RuntimeError(
            'Gmail rechazó la consulta. Confirma que Gmail API esté '
            'habilitada y autoriza de nuevo el permiso gmail.readonly. '
            f'Detalle: {error}'
        )
    return RuntimeError(f'No fue posible {action}: {error}')


def _obtener_mensaje_gmail(message_id):
    message_id = str(message_id or '').strip()
    if not message_id:
        raise ValueError('Falta el identificador del correo.')
    expected_account = _expected_gmail_account()
    service = _gmail_service()
    try:
        from googleapiclient.errors import HttpError
    except ImportError as error:
        raise RuntimeError(
            'Faltan las dependencias de Gmail. Ejecuta '
            'python -m pip install -r requirements.txt.'
        ) from error

    try:
        _validate_gmail_account(service, expected_account)
        message = service.users().messages().get(
            userId='me', id=message_id, format='full').execute()
        if str(message.get('id') or '') != message_id:
            raise RuntimeError('Gmail devolvió un mensaje distinto al solicitado.')
    except HttpError as error:
        raise _gmail_http_error(error, 'consultar el correo') from error
    except (ImportError, OSError) as error:
        raise RuntimeError(f'No fue posible consultar Gmail: {error}') from error
    return service, message


def obtener_contenido_correo_gmail(message_id):
    """Obtiene el texto de un mensaje al abrirlo, sin ejecutar su HTML."""
    _service, message = _obtener_mensaje_gmail(message_id)
    return _message_body(message.get('payload') or {})


def obtener_detalle_correo_gmail(message_id):
    """Obtiene el cuerpo y adjuntos compatibles del mensaje abierto."""
    _service, message = _obtener_mensaje_gmail(message_id)
    payload = message.get('payload') or {}
    return _message_body(payload), _message_attachments(payload)


def _decode_attachment(data):
    if not data:
        raise ValueError('Gmail no devolvió el contenido del adjunto.')
    padding = '=' * (-len(data) % 4)
    try:
        return base64.urlsafe_b64decode(data + padding)
    except (ValueError, TypeError) as error:
        raise RuntimeError('Gmail devolvió un adjunto con codificación inválida.') from error


def _validate_attachment_content(extension, content):
    if len(content) > MAX_GMAIL_ATTACHMENT_BYTES:
        raise ValueError('El adjunto supera el límite de 25 MB.')
    if extension == '.pdf':
        if b'%PDF-' not in content[:1024]:
            raise ValueError('El adjunto no parece ser un PDF válido.')
        return
    if extension == '.docx':
        try:
            with zipfile.ZipFile(BytesIO(content)) as archive:
                entries = set(archive.namelist())
        except (OSError, zipfile.BadZipFile) as error:
            raise ValueError('El adjunto no parece ser un DOCX válido.') from error
        if not {'[Content_Types].xml', 'word/document.xml'}.issubset(entries):
            raise ValueError('El adjunto no parece ser un DOCX válido.')


def obtener_adjunto_correo_gmail(message_id, attachment):
    """Obtiene un PDF/DOCX adjunto y comprueba su tipo antes de guardarlo."""
    message_id = str(message_id or '').strip()
    if not message_id:
        raise ValueError('Falta el identificador del correo.')
    if not isinstance(attachment, dict):
        raise ValueError('Los datos del adjunto no son válidos.')

    filename = str(attachment.get('filename') or '')
    extension = Path(filename).suffix.casefold()
    if extension not in {'.pdf', '.docx'}:
        raise ValueError('Solo se permiten adjuntos PDF y DOCX.')
    try:
        size = int(attachment.get('size') or 0)
    except (TypeError, ValueError) as error:
        raise ValueError('El tamaño del adjunto no es válido.') from error
    if size > MAX_GMAIL_ATTACHMENT_BYTES:
        raise ValueError('El adjunto supera el límite de 25 MB.')

    inline_data = str(attachment.get('inline_data') or '')
    if inline_data:
        content = _decode_attachment(inline_data)
    else:
        attachment_id = str(attachment.get('attachment_id') or '').strip()
        if not attachment_id:
            raise ValueError('Gmail no proporcionó un identificador de adjunto.')
        expected_account = _expected_gmail_account()
        service = _gmail_service()
        try:
            from googleapiclient.errors import HttpError
        except ImportError as error:
            raise RuntimeError(
                'Faltan las dependencias de Gmail. Ejecuta '
                'python -m pip install -r requirements.txt.'
            ) from error
        try:
            _validate_gmail_account(service, expected_account)
            response = service.users().messages().attachments().get(
                userId='me',
                messageId=message_id,
                id=attachment_id,
            ).execute()
            content = _decode_attachment(response.get('data'))
        except HttpError as error:
            raise _gmail_http_error(error, 'descargar el adjunto') from error
        except (ImportError, OSError) as error:
            raise RuntimeError(
                f'No fue posible descargar el adjunto: {error}'
            ) from error

    _validate_attachment_content(extension, content)
    return content


def marcar_correo_recibido_local(message_id):
    """Actualiza el estado local en caché sin modificar el mensaje en Gmail."""
    message_id = str(message_id or '').strip()
    if not message_id:
        raise ValueError('Falta el identificador del correo.')
    record = _RECORD_CACHE.get(message_id)
    if record is not None:
        _RECORD_CACHE[message_id] = (
            record[:8] + ('Recibido',) + record[9:]
        )


def _cached_inbox_records(service, account, configurations, message_ids):
    global _CACHE_ACCOUNT, _CACHE_CONFIGURATIONS
    global _RECORD_CACHE

    signature = _configuration_signature(configurations)
    if account != _CACHE_ACCOUNT or signature != _CACHE_CONFIGURATIONS:
        _RECORD_CACHE = {}
        _CACHE_ACCOUNT = account
        _CACHE_CONFIGURATIONS = signature

    current_ids = [
        str(reference.get('id') or '')
        for reference in message_ids
        if reference.get('id')
    ]
    missing_ids = [
        message_id for message_id in current_ids
        if message_id not in _RECORD_CACHE
    ][:FULL_MESSAGE_BATCH_SIZE]
    for message_id in missing_ids:
        fetched_records = _filtered_records(
            service, [{'id': message_id}], configurations)
        _RECORD_CACHE[message_id] = next(
            (record for record in fetched_records
             if record[14] == message_id),
            None,
        )

    current_id_set = set(current_ids)
    _RECORD_CACHE = {
        message_id: record
        for message_id, record in _RECORD_CACHE.items()
        if message_id in current_id_set
    }

    records = []
    for message_id in current_ids:
        if message_id not in _RECORD_CACHE:
            continue
        record = _RECORD_CACHE[message_id]
        if record is None:
            continue
        records.append(record)
    records.sort(
        key=lambda record: (
            bool(record[15]) if len(record) > 15 else False,
            record[12],
        ),
        reverse=True,
    )
    counts = Counter(record[0].casefold() for record in records)
    updated_records = []
    for record in records:
        count = counts[record[0].casefold()]
        record = record[:10] + (
            'Posible folio repetido' if count > 1 else '',
            str(count),
        ) + record[12:]
        _RECORD_CACHE[record[14]] = record
        updated_records.append(record)
    pending_count = sum(
        message_id not in _RECORD_CACHE for message_id in current_ids)
    return updated_records, pending_count


def obtener_correos_gmail():
    expected_account = _expected_gmail_account()
    configurations = obtener_configuraciones_folio()
    service = _gmail_service()
    try:
        from googleapiclient.errors import HttpError
    except ImportError as error:
        raise RuntimeError(
            'Faltan las dependencias de Gmail. Ejecuta '
            'python -m pip install -r requirements.txt.'
        ) from error
    try:
        account = _validate_gmail_account(service, expected_account)
        message_ids = _list_message_ids(service)
        return _cached_inbox_records(
            service, account, configurations, message_ids)
    except HttpError as error:
        status = getattr(getattr(error, 'resp', None), 'status', None)
        details = str(error).casefold()
        if status in (403, 429) and (
                'quota' in details or 'rate limit' in details
                or 'units per minute' in details):
            raise RuntimeError(
                'Gmail alcanzó el límite de consultas por minuto. '
                'La aplicación reintentará en la siguiente actualización.'
            ) from error
        if status in (401, 403):
            raise RuntimeError(
                'Gmail rechazó la consulta. Confirma que Gmail API esté '
                'habilitada y autoriza de nuevo el permiso gmail.readonly. '
                f'Detalle: {error}'
            ) from error
        raise RuntimeError(f'No fue posible consultar Gmail: {error}') from error
    except ImportError as error:
        raise RuntimeError(
            'Faltan las dependencias de Gmail. Ejecuta '
            'python -m pip install -r requirements.txt.'
        ) from error
    except OSError as error:
        raise RuntimeError(f'No fue posible consultar Gmail: {error}') from error
