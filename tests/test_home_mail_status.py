import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from views.home import AppGestiónInstitucional


class HomeMailStatusTests(unittest.TestCase):
    def test_pagination_slices_records_and_clamps_out_of_range_pages(self):
        records = list(range(51))

        page, page_number, total_pages = AppGestiónInstitucional.page_slice(
            records, 1, 25)
        self.assertEqual(page, list(range(25, 50)))
        self.assertEqual((page_number, total_pages), (1, 3))

        final_page, page_number, total_pages = AppGestiónInstitucional.page_slice(
            records, 99, 25)
        self.assertEqual(final_page, [50])
        self.assertEqual((page_number, total_pages), (2, 3))

    def test_pagination_rejects_non_positive_page_size(self):
        with self.assertRaises(ValueError):
            AppGestiónInstitucional.page_slice([1], 0, 0)

    def test_mail_filter_supports_unread_received_and_all_states(self):
        unread = ('folio', 'RECIBIDA', 'Asunto', 'Ana', 'Bandeja', 'Normal',
                  'A', 'Sin asignar', 'No leído', '2026-11-09')
        received = unread[:8] + ('Recibido',) + unread[9:]

        self.assertEqual(
            AppGestiónInstitucional.matching(
                [unread, received], state='No leído'),
            [unread],
        )
        self.assertEqual(
            AppGestiónInstitucional.matching(
                [unread, received], state='Recibido'),
            [received],
        )
        self.assertEqual(
            AppGestiónInstitucional.matching([unread, received]),
            [unread, received],
        )

    @patch('views.home.marcar_correo_recibido_local')
    def test_opening_email_updates_its_local_read_status(self, mark_read):
        record = ('IPN/CVDRD/050/2026', 'RECIBIDA', 'Asunto', 'Ana',
                  'Bandeja de Entrada', 'Normal', 'A', 'Sin asignar',
                  'No leído', '2026-11-09', '', '1',
                  '2026-11-09T12:00:00Z', 'ana@example.com', 'message-id')
        app = SimpleNamespace(
            records=[record],
            _actualizar_metricas_correos=Mock(),
            filter_rows=Mock(),
        )

        AppGestiónInstitucional._mostrar_correo_leido(app, 'message-id')

        self.assertEqual(app.records[0][8], 'Recibido')
        mark_read.assert_called_once_with('message-id')
        app._actualizar_metricas_correos.assert_called_once_with()
        app.filter_rows.assert_called_once_with()

    def test_loaded_email_content_marks_message_received(self):
        app = SimpleNamespace(
            _mostrar_correo_leido=Mock(),
            _mostrar_adjuntos=Mock(),
        )
        dialog = Mock()
        dialog.winfo_exists.return_value = True
        body_text = Mock()
        attachments_frame = Mock()
        record = ('folio', 'RECIBIDA', 'Asunto', 'Ana', 'Bandeja', 'Normal',
                  'A', 'Sin asignar', 'No leído', '2026-12-02', '', '1',
                  'date', 'ana@example.com', 'message-id')

        AppGestiónInstitucional._mostrar_detalle_correo(
            app, dialog, body_text, attachments_frame, record,
            body='Texto del mensaje', attachments=[])

        app._mostrar_correo_leido.assert_called_once_with('message-id')
        app._mostrar_adjuntos.assert_called_once_with(
            dialog, attachments_frame, 'message-id', [])
        body_text.insert.assert_called_once_with('1.0', 'Texto del mensaje')
        body_text.configure.assert_any_call(state='disabled')

    def test_failed_email_load_does_not_mark_message_received(self):
        app = SimpleNamespace(
            _mostrar_correo_leido=Mock(),
            _mostrar_adjuntos=Mock(),
        )
        dialog = Mock()
        dialog.winfo_exists.return_value = True
        body_text = Mock()
        attachments_frame = Mock()
        record = ('folio', 'RECIBIDA', 'Asunto', 'Ana', 'Bandeja', 'Normal',
                  'A', 'Sin asignar', 'No leído', '2026-12-02', '', '1',
                  'date', 'ana@example.com', 'message-id')

        AppGestiónInstitucional._mostrar_detalle_correo(
            app, dialog, body_text, attachments_frame, record,
            error=RuntimeError('sin conexión'))

        app._mostrar_correo_leido.assert_not_called()
        app._mostrar_adjuntos.assert_called_once_with(
            dialog, attachments_frame, 'message-id', [],
            error='No se pudieron consultar los adjuntos.')
        self.assertIn(
            'sin conexión', body_text.insert.call_args.args[1])

    @patch('views.home.threading.Thread')
    def test_mail_refresh_starts_gmail_lookup_in_background(self, thread):
        app = SimpleNamespace(
            puede_ver_correspondencia=True,
            _mail_refresh_in_progress=False,
            _mail_loading=False,
            _mail_last_refresh_at=None,
            _correo_widgets_existen=Mock(return_value=True),
            refresh_mail_button=Mock(),
            mail_summary=Mock(),
            filter_rows=Mock(),
        )

        AppGestiónInstitucional.actualizar_correos(app)

        app.refresh_mail_button.configure.assert_called_once_with(
            state='disabled', text='Actualizando...')
        self.assertEqual(
            app.mail_summary.configure.call_args.kwargs['text'],
            'Consultando Gmail...')
        thread.assert_called_once()
        thread.return_value.start.assert_called_once_with()

    @patch('views.home.threading.Thread')
    @patch('views.home.time.monotonic', return_value=100)
    def test_mail_refresh_observes_one_minute_cooldown(
            self, _monotonic, thread):
        app = SimpleNamespace(
            puede_ver_correspondencia=True,
            _mail_refresh_in_progress=False,
            _mail_last_refresh_at=99.5,
            _correo_widgets_existen=Mock(return_value=True),
            mail_summary=Mock(),
        )

        AppGestiónInstitucional.actualizar_correos(app)

        app.mail_summary.configure.assert_called_once()
        self.assertIn(
            'La siguiente actualización',
            app.mail_summary.configure.call_args.kwargs['text'])
        thread.assert_not_called()

    def test_mail_result_is_ignored_after_home_widgets_are_destroyed(self):
        app = SimpleNamespace(
            _mail_refresh_in_progress=True,
            _mail_loading=True,
            _correo_widgets_existen=Mock(return_value=False),
        )

        AppGestiónInstitucional._mostrar_resultado_correos(
            app, records=[], error=None)

        self.assertFalse(app._mail_refresh_in_progress)
        self.assertFalse(app._mail_loading)


if __name__ == '__main__':
    unittest.main()
