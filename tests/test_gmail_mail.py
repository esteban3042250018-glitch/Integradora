import base64
from io import BytesIO
import unittest
import zipfile
from unittest.mock import Mock, patch

from model import gmail_mail
from model.folio_format import build_configuration, render_folio
from model.gmail_mail import (
    SCOPES,
    _cached_inbox_records,
    _filtered_records,
    _list_message_ids,
    _message_attachments,
    obtener_adjunto_correo_gmail,
    obtener_detalle_correo_gmail,
    marcar_correo_recibido_local,
)


def _encoded_body(text):
    return base64.urlsafe_b64encode(text.encode('utf-8')).decode('ascii').rstrip('=')


def _encoded_bytes(content):
    return base64.urlsafe_b64encode(content).decode('ascii').rstrip('=')


class GmailMailTests(unittest.TestCase):
    def setUp(self):
        gmail_mail._CACHE_ACCOUNT = None
        gmail_mail._CACHE_CONFIGURATIONS = None
        gmail_mail._RECORD_CACHE = {}

    def test_gmail_query_is_limited_to_allowed_sender(self):
        service = Mock()
        list_messages = service.users.return_value.messages.return_value.list
        list_messages.return_value.execute.return_value = {'messages': []}

        self.assertEqual(_list_message_ids(service), [])
        self.assertEqual(
            list_messages.call_args.kwargs['q'],
            'in:inbox from:cvdrdurango@ipn.mx',
        )

    def test_reads_subject_and_body_and_accepts_all_database_formats(self):
        configurations = [
            build_configuration('IPN/CVDRD/{numero}/{ano}', 3, 'Arial', 10),
            build_configuration('DG/{numero}-OF/{ano}', 5, 'Arial', 10),
        ]
        registered_folio = render_folio(50, configurations[0], 2026)
        body_folio = render_folio(23, configurations[1], 2026)
        messages = [
            {
                'id': 'subject-match',
                'payload': {
                    'headers': [
                        {'name': 'Subject', 'value': f'Oficio {registered_folio}'},
                        {'name': 'From',
                         'value': 'Ana Pérez <cvdrdurango@ipn.mx>'},
                    ],
                    'body': {},
                },
                'labelIds': ['INBOX', 'UNREAD'],
                'internalDate': '1796227200000',
            },
            {
                'id': 'body-match',
                'payload': {
                    'headers': [
                        {'name': 'Subject', 'value': 'Solicitud recibida'},
                        {'name': 'From', 'value': 'cvdrdurango@ipn.mx'},
                    ],
                    'mimeType': 'text/html',
                    'body': {'data': _encoded_body(
                        f'<p>Se solicita {body_folio}</p>')},
                },
                'labelIds': ['INBOX'],
                'internalDate': '1796140800000',
            },
            {
                'id': 'not-matching',
                'payload': {
                    'headers': [
                        {'name': 'Subject', 'value': 'Mensaje sin folio'},
                        {'name': 'From', 'value': 'otra@example.com'},
                    ],
                    'body': {'data': _encoded_body('Solo texto común')},
                },
                'labelIds': ['INBOX'],
                'internalDate': '1796054400000',
            },
        ]
        service = Mock()
        messages_api = service.users.return_value.messages.return_value
        messages_api.get.return_value.execute.side_effect = messages

        records = _filtered_records(
            service, [{'id': item['id']} for item in messages], configurations)

        self.assertEqual(len(records), 2)
        self.assertEqual(records[0][0], registered_folio)
        self.assertEqual(records[0][2], f'Oficio {registered_folio}')
        self.assertEqual(records[0][3], 'Ana Pérez')
        self.assertEqual(records[0][13], 'cvdrdurango@ipn.mx')
        self.assertEqual(records[0][8], 'No leído')
        self.assertEqual(records[1][0], body_folio)
        self.assertEqual(records[1][2], 'Solicitud recibida')
        self.assertEqual(records[1][3], 'cvdrdurango@ipn.mx')
        self.assertTrue(records[0][15])
        self.assertTrue(records[1][15])
        self.assertNotIn('Se solicita', records[1])

    @patch('model.gmail_folio.CONFIG', return_value='')
    def test_only_includes_the_allowed_sender(self, _config):
        configuration = build_configuration(
            'IPN/CVDRD/{numero}/{ano}', 3, 'Arial', 10)
        messages = [
            {
                'id': 'linkedin-domain',
                'payload': {
                    'headers': [
                        {'name': 'Subject', 'value': 'IPN/CVDRD/050/2026'},
                        {'name': 'From', 'value': 'Avisos <avisos@linkedin.com>'},
                    ],
                    'body': {},
                },
            },
            {
                'id': 'linkedin-subdomain',
                'payload': {
                    'headers': [
                        {'name': 'Subject', 'value': 'IPN/CVDRD/051/2026'},
                        {'name': 'From',
                         'value': 'avisos@notifications.linkedin.com'},
                    ],
                    'body': {},
                },
            },
            {
                'id': 'linkedin-display-name',
                'payload': {
                    'headers': [
                        {'name': 'Subject', 'value': 'IPN/CVDRD/052/2026'},
                        {'name': 'From',
                         'value': 'LinkedIn Avisos <avisos@mailer.example>'},
                    ],
                    'body': {},
                },
            },
            {
                'id': 'phone-verification',
                'payload': {
                    'headers': [
                        {'name': 'Subject', 'value': 'IPN/CVDRD/053/2026'},
                        {'name': 'From',
                         'value': 'noreply-phone-verification@gmail.com'},
                    ],
                    'body': {},
                },
            },
            {
                'id': 'wetransfer',
                'payload': {
                    'headers': [
                        {'name': 'Subject', 'value': 'IPN/CVDRD/054/2026'},
                        {'name': 'From',
                         'value': 'WeTransfer <noreply@wetransfer.com>'},
                    ],
                    'body': {},
                },
            },
            {
                'id': 'divyder-not-allowed',
                'payload': {
                    'headers': [
                        {'name': 'Subject', 'value': 'IPN/CVDRD/055/2026'},
                        {'name': 'From', 'value': 'divyder@ipn.mx'},
                    ],
                    'body': {},
                },
            },
            {
                'id': 'allowed-sender',
                'payload': {
                    'headers': [
                        {'name': 'Subject', 'value': 'IPN/CVDRD/056/2026'},
                        {'name': 'From',
                         'value': 'CVDR Unidad Durango <cvdrdurango@ipn.mx>'},
                    ],
                    'body': {},
                },
            },
        ]
        service = Mock()
        get_message = service.users.return_value.messages.return_value.get
        get_message.return_value.execute.side_effect = messages

        records = _filtered_records(
            service, [{'id': item['id']} for item in messages],
            [configuration])

        self.assertEqual([record[14] for record in records], ['allowed-sender'])

    @patch('model.gmail_folio.CONFIG', return_value='')
    def test_includes_unregistered_folios_after_database_matches(self, _config):
        configuration = build_configuration(
            'IPN/CVDRD/{numero}/{ano}', 3, 'Arial', 10)
        registered_folio = render_folio(50, configuration, 2026)
        messages = [
            {
                'id': 'unregistered-newer',
                'payload': {
                    'headers': [
                        {'name': 'Subject', 'value': 'DIR/ADM/123/2026'},
                        {'name': 'From', 'value': 'cvdrdurango@ipn.mx'},
                    ],
                    'body': {},
                },
                'internalDate': '1796227200000',
            },
            {
                'id': 'registered-older',
                'payload': {
                    'headers': [
                        {'name': 'Subject',
                         'value': f'Oficio {registered_folio}'},
                        {'name': 'From', 'value': 'cvdrdurango@ipn.mx'},
                    ],
                    'body': {},
                },
                'internalDate': '1796054400000',
            },
            {
                'id': 'unregistered-office-style',
                'payload': {
                    'headers': [
                        {'name': 'Subject', 'value': 'DG/005-OF/2026'},
                        {'name': 'From', 'value': 'cvdrdurango@ipn.mx'},
                    ],
                    'body': {},
                },
                'internalDate': '1796140800000',
            },
            {
                'id': 'date-only',
                'payload': {
                    'headers': [
                        {'name': 'Subject', 'value': 'Cita RFC-2026-03-19'},
                        {'name': 'From', 'value': 'cvdrdurango@ipn.mx'},
                    ],
                    'body': {},
                },
                'internalDate': '1796313600000',
            },
        ]
        service = Mock()
        get_message = service.users.return_value.messages.return_value.get
        get_message.return_value.execute.side_effect = messages

        records = _filtered_records(
            service, [{'id': item['id']} for item in messages],
            [configuration])

        self.assertEqual([record[14] for record in records], [
            'registered-older', 'unregistered-newer',
            'unregistered-office-style'])
        self.assertTrue(records[0][15])
        self.assertFalse(records[1][15])
        self.assertFalse(records[2][15])
        self.assertEqual(records[1][0], 'DIR/ADM/123/2026')
        self.assertEqual(records[2][0], 'DG/005-OF/2026')

    @patch('model.gmail_folio.CONFIG', return_value='')
    def test_accepts_extended_unregistered_folio_formats(self, _config):
        configuration = build_configuration(
            'IPN/CVDRD/{numero}/{ano}', 3, 'Arial', 10)
        messages = [
            {
                'id': 'extended-format',
                'payload': {
                    'headers': [
                        {
                            'name': 'Subject',
                            'value': (
                                'Referencia '
                                'XYZ/AREA/DIR/DEPTO/ORG/000123/2026/REV-A'
                            ),
                        },
                        {'name': 'From', 'value': 'cvdrdurango@ipn.mx'},
                    ],
                    'body': {},
                },
            },
            {
                'id': 'labeled-number',
                'payload': {
                    'headers': [
                        {
                            'name': 'Subject',
                            'value': 'Solicitud - Folio No. 76231',
                        },
                        {'name': 'From', 'value': 'cvdrdurango@ipn.mx'},
                    ],
                    'body': {},
                },
            },
        ]
        service = Mock()
        get_message = service.users.return_value.messages.return_value.get
        get_message.return_value.execute.side_effect = messages

        records = _filtered_records(
            service, [{'id': item['id']} for item in messages],
            [configuration])

        self.assertEqual(
            [record[0] for record in records],
            [
                'XYZ/AREA/DIR/DEPTO/ORG/000123/2026/REV-A',
                '76231',
            ],
        )
        self.assertTrue(all(not record[15] for record in records))

    @patch('model.gmail_mail._filtered_records')
    def test_cached_records_keep_database_folios_first(self, filter_messages):
        configuration = build_configuration(
            'IPN/CVDRD/{numero}/{ano}', 3, 'Arial', 10)
        unregistered = (
            'DIR/ADM/123/2026', 'RECIBIDA', 'Asunto', 'Ana',
            'Bandeja de Entrada', 'Normal', 'A', 'Sin asignar',
            'Recibido', '2026-12-02', '', '1',
            '2026-12-02T10:00:00-06:00', 'ana@example.com',
            'unregistered', False,
        )
        registered = (
            'IPN/CVDRD/050/2026', 'RECIBIDA', 'Asunto', 'Luis',
            'Bandeja de Entrada', 'Normal', 'L', 'Sin asignar',
            'Recibido', '2026-12-01', '', '1',
            '2026-12-01T10:00:00-06:00', 'luis@example.com',
            'registered', True,
        )
        filter_messages.side_effect = [[unregistered], [registered]]

        records, pending = _cached_inbox_records(
            Mock(), 'ana@example.com', [configuration],
            [{'id': 'unregistered'}, {'id': 'registered'}])

        self.assertEqual(pending, 0)
        self.assertEqual(
            [record[14] for record in records],
            ['registered', 'unregistered'],
        )

    def test_gmail_permission_is_read_only(self):
        self.assertEqual(
            SCOPES, ['https://www.googleapis.com/auth/gmail.readonly'])

    @patch('model.gmail_mail.CONFIG', return_value='expected@gmail.com')
    @patch('model.gmail_mail._gmail_service')
    def test_fetches_body_only_for_opened_message_and_strips_html(
            self, gmail_service, _config):
        gmail_mail._CACHE_ACCOUNT = 'expected@gmail.com'
        service = gmail_service.return_value
        get_message = service.users.return_value.messages.return_value.get
        get_message.return_value.execute.return_value = {
            'id': 'opened-id',
            'payload': {
                'mimeType': 'text/html',
                'body': {'data': _encoded_body(
                    '<p>Contenido <b>visible</b></p>'
                    '<script>alert(1)</script>')},
                'parts': [{
                    'filename': 'anexo.pdf',
                    'mimeType': 'application/pdf',
                    'body': {
                        'attachmentId': 'pdf-attachment',
                        'size': 25,
                    },
                }],
            },
        }

        body, attachments = obtener_detalle_correo_gmail('opened-id')

        self.assertIn('Contenido', body)
        self.assertIn('visible', body)
        self.assertNotIn('<b>', body)
        self.assertNotIn('alert(1)', body)
        self.assertEqual([item['filename'] for item in attachments], ['anexo.pdf'])
        get_message.assert_called_once_with(
            userId='me', id='opened-id', format='full')

    def test_attachment_listing_includes_only_pdf_and_docx(self):
        attachments = _message_attachments({
            'parts': [
                {
                    'filename': 'anexo.PDF',
                    'mimeType': 'application/pdf',
                    'body': {'attachmentId': 'pdf-id', 'size': 100},
                },
                {
                    'filename': 'formato.docx',
                    'mimeType': 'application/octet-stream',
                    'body': {'data': _encoded_body('inline'), 'size': 6},
                },
                {
                    'filename': 'imagen.png',
                    'mimeType': 'image/png',
                    'body': {'attachmentId': 'image-id', 'size': 10},
                },
            ],
        })

        self.assertEqual(
            [item['filename'] for item in attachments],
            ['anexo.PDF', 'formato.docx'])

    @patch('model.gmail_mail.CONFIG', return_value='expected@gmail.com')
    @patch('model.gmail_mail._gmail_service')
    def test_downloads_and_validates_pdf_attachment(
            self, gmail_service, _config):
        gmail_mail._CACHE_ACCOUNT = 'expected@gmail.com'
        service = gmail_service.return_value
        messages = service.users.return_value.messages.return_value
        get_attachment = messages.attachments.return_value.get
        get_attachment.return_value.execute.return_value = {
            'data': _encoded_bytes(b'%PDF-1.7\nexample'),
        }
        attachment = {
            'filename': 'anexo.pdf',
            'extension': '.pdf',
            'attachment_id': 'attachment-id',
            'size': 16,
        }

        content = obtener_adjunto_correo_gmail('message-id', attachment)

        self.assertTrue(content.startswith(b'%PDF-'))
        get_attachment.assert_called_once_with(
            userId='me', messageId='message-id', id='attachment-id')

    def test_accepts_valid_inline_docx_attachment(self):
        document = BytesIO()
        with zipfile.ZipFile(document, 'w') as archive:
            archive.writestr('[Content_Types].xml', '<Types/>')
            archive.writestr('word/document.xml', '<document/>')
        content = document.getvalue()
        attachment = {
            'filename': 'formato.docx',
            'inline_data': _encoded_bytes(content),
            'size': len(content),
        }

        self.assertEqual(
            obtener_adjunto_correo_gmail('message-id', attachment),
            content)

    @patch('model.gmail_mail._gmail_service')
    def test_rejects_non_pdf_or_docx_attachment_before_request(self, gmail_service):
        with self.assertRaisesRegex(ValueError, 'Solo se permiten'):
            obtener_adjunto_correo_gmail(
                'message-id', {'filename': 'programa.exe'})

        gmail_service.assert_not_called()

    def test_local_read_status_updates_cached_record_without_gmail_write(self):
        record = (
            'IPN/CVDRD/050/2026', 'RECIBIDA', 'Asunto', 'Ana',
            'Bandeja de Entrada', 'Normal', 'A', 'Sin asignar',
            'No leído', '2026-12-02', '', '1',
            '2026-12-02T10:00:00-06:00', 'ana@example.com', 'message-id',
        )
        gmail_mail._RECORD_CACHE['message-id'] = record

        marcar_correo_recibido_local('message-id')

        self.assertEqual(gmail_mail._RECORD_CACHE['message-id'][8], 'Recibido')
        self.assertEqual(gmail_mail._RECORD_CACHE['message-id'][2], 'Asunto')

    @patch('model.gmail_mail._list_message_ids', return_value=[])
    @patch('model.gmail_mail._filtered_records')
    def test_new_database_format_rechecks_previously_cached_messages(
            self, filter_messages, _list_messages):
        first_configuration = build_configuration(
            'IPN/CVDRD/{numero}/{ano}', 3, 'Arial', 10)
        new_configuration = build_configuration(
            'DG/{numero}-OF/{ano}', 5, 'Arial', 10)
        record = (
            'IPN/CVDRD/050/2026', 'RECIBIDA', 'Asunto', 'Ana',
            'Bandeja de Entrada', 'Normal', 'A', 'Sin asignar',
            'Recibido', '2026-12-02', '', '1',
            '2026-12-02T10:00:00-06:00', 'ana@example.com', 'message-id',
        )
        filter_messages.side_effect = [[record], [record]]
        service = Mock()
        references = [{'id': 'message-id'}]

        _cached_inbox_records(
            service, 'ana@example.com', [first_configuration], references)
        _cached_inbox_records(
            service, 'ana@example.com',
            [first_configuration, new_configuration], references)

        self.assertEqual(filter_messages.call_count, 2)

    @patch('model.gmail_mail._filtered_records')
    def test_scans_full_inbox_in_quota_safe_batches(self, filter_messages):
        configuration = build_configuration(
            'IPN/CVDRD/{numero}/{ano}', 3, 'Arial', 10)
        references = [{'id': f'message-{index}'} for index in range(25)]

        def make_records(_service, batch, _configurations):
            return [
                (
                    'IPN/CVDRD/050/2026', 'RECIBIDA', 'Asunto', 'Ana',
                    'Bandeja de Entrada', 'Normal', 'A', 'Sin asignar',
                    'Recibido', '2026-12-02', '', '1',
                    '2026-12-02T10:00:00-06:00', 'ana@example.com',
                    reference['id'],
                )
                for reference in batch
            ]

        filter_messages.side_effect = make_records

        first_records, first_pending = _cached_inbox_records(
            Mock(), 'ana@example.com', [configuration], references)
        next_records, next_pending = _cached_inbox_records(
            Mock(), 'ana@example.com', [configuration], references)

        self.assertEqual(len(filter_messages.call_args_list[:20]), 20)
        self.assertTrue(all(
            len(call.args[1]) == 1
            for call in filter_messages.call_args_list[:20]))
        self.assertEqual((len(first_records), first_pending), (20, 5))
        self.assertEqual((len(next_records), next_pending), (25, 0))

    @patch('model.gmail_mail._filtered_records')
    def test_partial_batch_failure_resumes_at_first_unprocessed_message(
            self, filter_messages):
        configuration = build_configuration(
            'IPN/CVDRD/{numero}/{ano}', 3, 'Arial', 10)
        references = [{'id': f'message-{index}'} for index in range(25)]
        record_template = (
            'IPN/CVDRD/050/2026', 'RECIBIDA', 'Asunto', 'Ana',
            'Bandeja de Entrada', 'Normal', 'A', 'Sin asignar',
            'Recibido', '2026-12-02', '', '1',
            '2026-12-02T10:00:00-06:00', 'ana@example.com',
        )
        successful_ids = []

        def fail_after_ten(_service, batch, _configurations):
            message_id = batch[0]['id']
            if len(successful_ids) == 10:
                raise RuntimeError('quota')
            successful_ids.append(message_id)
            return [record_template + (message_id,)]

        filter_messages.side_effect = fail_after_ten

        with self.assertRaisesRegex(RuntimeError, 'quota'):
            _cached_inbox_records(
                Mock(), 'ana@example.com', [configuration], references)

        filter_messages.side_effect = lambda _service, batch, _configurations: [
            record_template + (reference['id'],)
            for reference in batch
        ]
        records, pending = _cached_inbox_records(
            Mock(), 'ana@example.com', [configuration], references)

        self.assertEqual(
            filter_messages.call_args_list[11].args[1][0]['id'],
            'message-10')
        self.assertEqual((len(records), pending), (25, 0))

    @patch('model.gmail_mail.CONFIG', return_value='expected@gmail.com')
    @patch('model.gmail_mail._gmail_service')
    @patch('model.gmail_mail.obtener_configuraciones_folio', return_value=[])
    @patch('model.gmail_mail._list_message_ids')
    def test_rejects_authorizing_a_different_gmail_account(
            self, list_messages, _configurations, gmail_service, _config):
        service = gmail_service.return_value
        service.users.return_value.getProfile.return_value.execute.return_value = {
            'emailAddress': 'another@gmail.com',
        }

        with self.assertRaisesRegex(RuntimeError, 'no coincide'):
            gmail_mail.obtener_correos_gmail()

        list_messages.assert_not_called()


if __name__ == '__main__':
    unittest.main()
