import base64
import hashlib
import stat
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, call, patch

from controller.config import load_sftp_config
from controller.sftp_storage import (
    _host_key_fingerprint_matches,
    descargar_adjunto_del_servidor,
    descargar_archivo_del_servidor,
    listar_archivos_servidor,
    upload_adjunto_oficio,
    upload_oficio_file,
    transferir_oficio_a_estado,
    revertir_transferencia_oficio,
    ruta_cache_pdf_servidor,
    ruta_cache_adjunto_servidor,
    upload_file_to_server,
)


class FakeHostKey:
    def asbytes(self):
        return b'test SFTP host key'

    def get_fingerprint(self):
        return hashlib.md5(self.asbytes()).digest()


class SftpStorageTests(unittest.TestCase):
    def test_sftp_config_reads_server_settings(self):
        values = {
            'SFTP_HOST': ' sftp.example.org ',
            'SFTP_PORT': '2222',
            'SFTP_USER': ' user ',
            'SFTP_PASSWORD': 'password',
            'SFTP_REMOTE_DIR': '/srv/oficios',
            'SFTP_HOST_KEY_FINGERPRINT': 'SHA256:fingerprint',
        }

        def read_setting(name, default=None, cast=None):
            value = values.get(name, default)
            return cast(value) if cast and value is not None else value

        self.assertEqual(
            load_sftp_config(read_setting),
            {
                'host': 'sftp.example.org',
                'port': 2222,
                'username': 'user',
                'password': 'password',
                'remote_dir': '/srv/oficios',
                'host_key_fingerprint': 'SHA256:fingerprint',
                'state_dirs': {
                    'Creado': '/srv/oficios',
                    'Aprobado': '/var/www/documentos_aprobado',
                    'Enviado': '/var/www/documentos_enviado',
                    'Acusado': '/var/www/documentos_acuse',
                },
                'attachment_dirs': {
                    'Aprobado': '/var/www/documentos_aprobado',
                    'Acuse': '/var/www/documentos_acuse',
                    'Enviado': '/var/www/documentos_enviado',
                },
            },
        )

    def test_office_upload_uses_configured_state_folder(self):
        settings = {
            'remote_dir': '/srv/oficios',
            'state_dirs': {
                'Creado': '/srv/oficios',
                'Aprobado': '/srv/approved',
                'Enviado': '/srv/sent',
                'Acusado': '/srv/receipts',
            },
        }
        with patch(
            'controller.sftp_storage.upload_file_to_server',
            return_value='/srv/sent/Oficio_123.pdf',
        ) as upload, tempfile.TemporaryDirectory() as temporary_directory:
            local_file = Path(temporary_directory) / 'Oficio_123.pdf'
            local_file.write_bytes(b'%PDF')
            route = upload_oficio_file(local_file, 'Enviado', settings)

        self.assertEqual(route, '/srv/sent/Oficio_123.pdf')
        self.assertEqual(upload.call_args.args[1]['remote_dir'], '/srv/sent')

    def test_remote_office_moves_to_target_state_and_can_be_reverted(self):
        host_key = FakeHostKey()
        fingerprint = base64.b64encode(
            hashlib.sha256(host_key.asbytes()).digest()
        ).decode('ascii').rstrip('=')
        transport = MagicMock()
        transport.get_remote_server_key.return_value = host_key
        transport.is_authenticated.return_value = True
        sftp = MagicMock()
        sftp.stat.side_effect = [
            SimpleNamespace(st_mode=stat.S_IFDIR),
            FileNotFoundError(2, 'not found'),
            FileNotFoundError(2, 'not found'),
        ]
        sftp.listdir_attr.return_value = [
            SimpleNamespace(filename='Oficio_123.pdf', st_mode=stat.S_IFREG),
            SimpleNamespace(filename='Oficio_123.docx', st_mode=stat.S_IFREG),
        ]
        settings = {
            'host': 'sftp.example.org',
            'port': 22,
            'username': 'user',
            'password': 'password',
            'remote_dir': '/srv/oficios',
            'state_dirs': {
                'Creado': '/srv/oficios',
                'Aprobado': '/srv/approved',
                'Enviado': '/srv/sent',
                'Acusado': '/srv/receipts',
            },
            'host_key_fingerprint': f'SHA256:{fingerprint}',
        }

        with patch(
            'controller.sftp_storage.paramiko.Transport',
            return_value=transport,
        ), patch(
            'controller.sftp_storage.paramiko.SFTPClient.from_transport',
            return_value=sftp,
        ):
            route, operation = transferir_oficio_a_estado(
                '/srv/oficios/Oficio_123.pdf', 'IPN/123', 'Aprobado', settings,
            )
            revertir_transferencia_oficio(operation, settings)

        self.assertEqual(route, '/srv/approved/Oficio_123.pdf')
        self.assertEqual(sftp.rename.call_args_list[0].args, (
            '/srv/oficios/Oficio_123.pdf',
            '/srv/approved/Oficio_123.pdf',
        ))
        self.assertEqual(sftp.rename.call_args_list[1].args, (
            '/srv/oficios/Oficio_123.docx',
            '/srv/approved/Oficio_123.docx',
        ))
        self.assertEqual(sftp.rename.call_args_list[2].args, (
            '/srv/approved/Oficio_123.docx',
            '/srv/oficios/Oficio_123.docx',
        ))
        self.assertEqual(sftp.rename.call_args_list[3].args, (
            '/srv/approved/Oficio_123.pdf',
            '/srv/oficios/Oficio_123.pdf',
        ))

    def test_acused_office_stays_in_sent_folder(self):
        settings = {
            'remote_dir': '/srv/oficios',
            'state_dirs': {
                'Creado': '/srv/oficios',
                'Aprobado': '/srv/approved',
                'Enviado': '/srv/sent',
                'Acusado': '/srv/receipts',
            },
        }

        route, operation = transferir_oficio_a_estado(
            '/srv/sent/Oficio_IPN_123.pdf',
            'IPN/123',
            'Acusado',
            settings,
        )

        self.assertEqual(route, '/srv/sent/Oficio_IPN_123.pdf')
        self.assertIsNone(operation)

    def test_local_office_files_for_acused_state_are_uploaded_to_sent_folder(self):
        host_key = FakeHostKey()
        fingerprint = base64.b64encode(
            hashlib.sha256(host_key.asbytes()).digest()
        ).decode('ascii').rstrip('=')
        transport = MagicMock()
        transport.get_remote_server_key.return_value = host_key
        transport.is_authenticated.return_value = True
        sftp = MagicMock()
        sftp.stat.return_value = SimpleNamespace(st_mode=stat.S_IFDIR)
        sftp.put.side_effect = lambda _local, _remote, confirm: (
            SimpleNamespace(st_size=Path(_local).stat().st_size)
        )
        settings = {
            'host': 'sftp.example.org',
            'port': 22,
            'username': 'user',
            'password': 'password',
            'remote_dir': '/srv/oficios',
            'state_dirs': {
                'Creado': '/srv/oficios',
                'Aprobado': '/srv/approved',
                'Enviado': '/srv/sent',
                'Acusado': '/srv/receipts',
            },
            'host_key_fingerprint': f'SHA256:{fingerprint}',
        }

        with tempfile.TemporaryDirectory() as temporary_directory:
            folder = Path(temporary_directory)
            (folder / 'Oficio_IPN_123.pdf').write_bytes(b'%PDF')
            (folder / 'Oficio_IPN_123.docx').write_bytes(b'DOCX')
            with patch(
                'controller.sftp_storage.paramiko.Transport',
                return_value=transport,
            ), patch(
                'controller.sftp_storage.paramiko.SFTPClient.from_transport',
                return_value=sftp,
            ):
                route, operation = transferir_oficio_a_estado(
                    folder, 'IPN/123', 'Acusado', settings,
                )
                revertir_transferencia_oficio(operation, settings)

        self.assertEqual(route, '/srv/sent/Oficio_IPN_123.pdf')
        self.assertEqual(sftp.put.call_count, 2)
        self.assertEqual(
            sftp.remove.call_args_list,
            [
                call('/srv/sent/Oficio_IPN_123.pdf'),
                call('/srv/sent/Oficio_IPN_123.docx'),
            ],
        )

    def test_host_key_fingerprint_supports_sha256_and_md5(self):
        host_key = FakeHostKey()
        sha256_fingerprint = base64.b64encode(
            hashlib.sha256(host_key.asbytes()).digest()
        ).decode('ascii').rstrip('=')
        md5_fingerprint = ':'.join(
            f'{value:02x}' for value in host_key.get_fingerprint()
        )

        self.assertTrue(
            _host_key_fingerprint_matches(
                host_key, f'SHA256:{sha256_fingerprint}')
        )
        self.assertTrue(_host_key_fingerprint_matches(host_key, md5_fingerprint))
        self.assertFalse(
            _host_key_fingerprint_matches(host_key, 'SHA256:incorrect')
        )

    def test_upload_file_sends_pdf_to_configured_remote_folder(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            local_file = Path(temporary_directory) / 'Oficio_123.pdf'
            local_file.write_bytes(b'%PDF')
            host_key = FakeHostKey()
            fingerprint = base64.b64encode(
                hashlib.sha256(host_key.asbytes()).digest()
            ).decode('ascii').rstrip('=')
            transport = MagicMock()
            transport.get_remote_server_key.return_value = host_key
            transport.is_authenticated.return_value = True
            sftp = MagicMock()
            sftp.stat.return_value = SimpleNamespace(st_mode=stat.S_IFDIR)
            sftp.put.return_value = SimpleNamespace(st_size=4)
            settings = {
                'host': 'sftp.example.org',
                'port': 22,
                'username': 'user',
                'password': 'password',
                'remote_dir': '/srv/oficios',
                'state_dirs': {
                    'Creado': '/srv/oficios',
                    'Aprobado': '/srv/approved',
                    'Enviado': '/srv/sent',
                    'Acusado': '/srv/receipts',
                },
                'host_key_fingerprint': f'SHA256:{fingerprint}',
            }

            with patch(
                'controller.sftp_storage.paramiko.Transport',
                return_value=transport,
            ), patch(
                'controller.sftp_storage.paramiko.SFTPClient.from_transport',
                return_value=sftp,
            ):
                remote_path = upload_file_to_server(local_file, settings)

        self.assertEqual(remote_path, '/srv/oficios/Oficio_123.pdf')
        sftp.put.assert_called_once_with(
            str(local_file), remote_path, confirm=True)
        sftp.close.assert_called_once()
        transport.close.assert_called_once()

    def test_upload_file_rejects_unverified_host_key(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            local_file = Path(temporary_directory) / 'Oficio_123.pdf'
            local_file.write_bytes(b'%PDF')
            transport = MagicMock()
            transport.get_remote_server_key.return_value = FakeHostKey()
            settings = {
                'host': 'sftp.example.org',
                'port': 22,
                'username': 'user',
                'password': 'password',
                'remote_dir': '/srv/oficios',
                'host_key_fingerprint': 'SHA256:incorrect',
            }

            with patch(
                'controller.sftp_storage.paramiko.Transport',
                return_value=transport,
            ), self.assertRaisesRegex(RuntimeError, 'huella'):
                upload_file_to_server(local_file, settings)

            transport.auth_password.assert_not_called()
            transport.close.assert_called_once()

    def test_upload_permission_error_names_the_remote_destination(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            local_file = Path(temporary_directory) / 'Enviado_001.pdf'
            local_file.write_bytes(b'%PDF')
            host_key = FakeHostKey()
            fingerprint = base64.b64encode(
                hashlib.sha256(host_key.asbytes()).digest()
            ).decode('ascii').rstrip('=')
            transport = MagicMock()
            transport.get_remote_server_key.return_value = host_key
            transport.is_authenticated.return_value = True
            sftp = MagicMock()
            sftp.stat.return_value = SimpleNamespace(st_mode=stat.S_IFDIR)
            sftp.put.side_effect = PermissionError(13, 'Permission denied')
            settings = {
                'host': 'sftp.example.org',
                'port': 22,
                'username': 'user',
                'password': 'password',
                'remote_dir': '/var/www/documentos_enviado',
                'host_key_fingerprint': f'SHA256:{fingerprint}',
            }

            with patch(
                'controller.sftp_storage.paramiko.Transport',
                return_value=transport,
            ), patch(
                'controller.sftp_storage.paramiko.SFTPClient.from_transport',
                return_value=sftp,
            ), self.assertRaisesRegex(
                RuntimeError,
                'No se pudo guardar.*documentos_enviado.*permisos de escritura',
            ):
                upload_file_to_server(local_file, settings)

    def test_office_attachment_upload_uses_unique_name_containing_folio(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            local_file = Path(temporary_directory) / 'aprobacion.pdf'
            local_file.write_bytes(b'%PDF')
            uploaded = {}

            def capture_upload(staged_file, config):
                staged_file = Path(staged_file)
                uploaded['name'] = staged_file.name
                uploaded['content'] = staged_file.read_bytes()
                uploaded['config'] = config
                return f'/srv/oficios/{staged_file.name}'

            with patch(
                'controller.sftp_storage.upload_file_to_server',
                side_effect=capture_upload,
            ):
                remote_path = upload_adjunto_oficio(
                    local_file, 'IPN/CVDRD/001/2026', 'Aprobado')

            self.assertEqual(local_file.read_bytes(), b'%PDF')

        self.assertRegex(
            uploaded['name'],
            r'^Aprobado_IPN_CVDRD_001_2026_[0-9a-f]{32}\.pdf$',
        )
        self.assertEqual(
            uploaded['config']['remote_dir'],
            '/var/www/documentos_aprobado',
        )
        self.assertEqual(uploaded['content'], b'%PDF')
        self.assertTrue(remote_path.endswith(uploaded['name']))

    def test_sent_attachment_upload_uses_the_sent_documents_folder(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            local_file = Path(temporary_directory) / 'enviado.pdf'
            local_file.write_bytes(b'%PDF')
            uploaded = {}

            def capture_upload(staged_file, config):
                uploaded['config'] = config
                return f"{config['remote_dir']}/{Path(staged_file).name}"

            with patch(
                'controller.sftp_storage.upload_file_to_server',
                side_effect=capture_upload,
            ):
                remote_path = upload_adjunto_oficio(
                    local_file, 'IPN/001', 'Enviado',
                    {
                        'remote_dir': '/var/www/documentos',
                        'attachment_dirs': {
                            'Aprobado': '/var/www/documentos_aprobado',
                            'Acuse': '/var/www/documentos_acuse',
                            'Enviado': '/var/www/documentos_enviado',
                        },
                    },
                )

        self.assertTrue(remote_path.startswith('/var/www/documentos_enviado/'))
        self.assertEqual(
            uploaded['config']['remote_dir'],
            '/var/www/documentos_enviado',
        )

    def test_office_attachment_upload_rejects_unapproved_extensions(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            local_file = Path(temporary_directory) / 'script.exe'
            local_file.write_bytes(b'not an attachment')

            with patch(
                'controller.sftp_storage.upload_file_to_server',
            ) as upload:
                with self.assertRaisesRegex(ValueError, 'archivo debe ser'):
                    upload_adjunto_oficio(local_file, 'IPN/001', 'Acuse')

            upload.assert_not_called()

    def test_download_file_fetches_server_pdf_to_local_cache(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            local_file = Path(temporary_directory) / 'Oficio_123.pdf'
            host_key = FakeHostKey()
            fingerprint = base64.b64encode(
                hashlib.sha256(host_key.asbytes()).digest()
            ).decode('ascii').rstrip('=')
            transport = MagicMock()
            transport.get_remote_server_key.return_value = host_key
            transport.is_authenticated.return_value = True
            sftp = MagicMock()
            sftp.stat.return_value = SimpleNamespace(
                st_mode=stat.S_IFREG, st_size=4)
            sftp.get.side_effect = lambda _remote, local: Path(local).write_bytes(b'%PDF')
            settings = {
                'host': 'sftp.example.org',
                'port': 22,
                'username': 'user',
                'password': 'password',
                'remote_dir': '/srv/oficios',
                'state_dirs': {
                    'Creado': '/srv/oficios',
                    'Aprobado': '/srv/approved',
                    'Enviado': '/srv/sent',
                    'Acusado': '/srv/receipts',
                },
                'host_key_fingerprint': f'SHA256:{fingerprint}',
            }

            with patch(
                'controller.sftp_storage.paramiko.Transport',
                return_value=transport,
            ), patch(
                'controller.sftp_storage.paramiko.SFTPClient.from_transport',
                return_value=sftp,
            ):
                result = descargar_archivo_del_servidor(
                    '/srv/sent/Oficio_123.pdf', local_file, settings)

            self.assertEqual(result, local_file)
            self.assertEqual(local_file.read_bytes(), b'%PDF')
            sftp.get.assert_called_once()
            sftp.close.assert_called_once()
            transport.close.assert_called_once()

    def test_download_office_attachment_supports_word_files(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            local_file = Path(temporary_directory) / 'Aprobado_001.docx'
            host_key = FakeHostKey()
            fingerprint = base64.b64encode(
                hashlib.sha256(host_key.asbytes()).digest()
            ).decode('ascii').rstrip('=')
            transport = MagicMock()
            transport.get_remote_server_key.return_value = host_key
            transport.is_authenticated.return_value = True
            sftp = MagicMock()
            sftp.stat.return_value = SimpleNamespace(
                st_mode=stat.S_IFREG, st_size=4)
            sftp.get.side_effect = (
                lambda _remote, local: Path(local).write_bytes(b'DOCX')
            )
            settings = {
                'host': 'sftp.example.org',
                'port': 22,
                'username': 'user',
                'password': 'password',
                'remote_dir': '/srv/oficios',
                'host_key_fingerprint': f'SHA256:{fingerprint}',
            }

            with patch(
                'controller.sftp_storage.paramiko.Transport',
                return_value=transport,
            ), patch(
                'controller.sftp_storage.paramiko.SFTPClient.from_transport',
                return_value=sftp,
            ):
                result = descargar_adjunto_del_servidor(
                    '/srv/oficios/Aprobado_001.docx', local_file, settings)

            self.assertEqual(result, local_file)
            self.assertEqual(local_file.read_bytes(), b'DOCX')
            sftp.get.assert_called_once()

    def test_download_attachment_accepts_a_configured_category_folder(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            local_file = Path(temporary_directory) / 'Enviado_001.pdf'
            host_key = FakeHostKey()
            fingerprint = base64.b64encode(
                hashlib.sha256(host_key.asbytes()).digest()
            ).decode('ascii').rstrip('=')
            transport = MagicMock()
            transport.get_remote_server_key.return_value = host_key
            transport.is_authenticated.return_value = True
            sftp = MagicMock()
            sftp.stat.return_value = SimpleNamespace(
                st_mode=stat.S_IFREG, st_size=4)
            sftp.get.side_effect = (
                lambda _remote, local: Path(local).write_bytes(b'%PDF')
            )
            settings = {
                'host': 'sftp.example.org',
                'port': 22,
                'username': 'user',
                'password': 'password',
                'remote_dir': '/var/www/documentos',
                'attachment_dirs': {
                    'Aprobado': '/var/www/documentos_aprobado',
                    'Acuse': '/var/www/documentos_acuse',
                    'Enviado': '/var/www/documentos_enviado',
                },
                'host_key_fingerprint': f'SHA256:{fingerprint}',
            }

            with patch(
                'controller.sftp_storage.paramiko.Transport',
                return_value=transport,
            ), patch(
                'controller.sftp_storage.paramiko.SFTPClient.from_transport',
                return_value=sftp,
            ):
                result = descargar_adjunto_del_servidor(
                    '/var/www/documentos_enviado/Enviado_001.pdf',
                    local_file,
                    settings,
                )

            self.assertEqual(result, local_file)
            self.assertEqual(local_file.read_bytes(), b'%PDF')

    def test_download_file_rejects_path_outside_configured_folder(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            host_key = FakeHostKey()
            fingerprint = base64.b64encode(
                hashlib.sha256(host_key.asbytes()).digest()
            ).decode('ascii').rstrip('=')
            transport = MagicMock()
            transport.get_remote_server_key.return_value = host_key
            transport.is_authenticated.return_value = True
            sftp = MagicMock()
            settings = {
                'host': 'sftp.example.org',
                'port': 22,
                'username': 'user',
                'password': 'password',
                'remote_dir': '/srv/oficios',
                'host_key_fingerprint': f'SHA256:{fingerprint}',
            }

            with patch(
                'controller.sftp_storage.paramiko.Transport',
                return_value=transport,
            ), patch(
                'controller.sftp_storage.paramiko.SFTPClient.from_transport',
                return_value=sftp,
            ), self.assertRaisesRegex(ValueError, 'carpeta de estado'):
                descargar_archivo_del_servidor(
                    '/other/Oficio_123.pdf',
                    Path(temporary_directory) / 'Oficio_123.pdf',
                    settings,
                )

            sftp.get.assert_not_called()

    def test_list_server_files_uses_sftp_directory_not_local_history(self):
        host_key = FakeHostKey()
        fingerprint = base64.b64encode(
            hashlib.sha256(host_key.asbytes()).digest()
        ).decode('ascii').rstrip('=')
        transport = MagicMock()
        transport.get_remote_server_key.return_value = host_key
        transport.is_authenticated.return_value = True
        sftp = MagicMock()
        sftp.stat.return_value = SimpleNamespace(st_mode=stat.S_IFDIR)
        sftp.listdir_attr.return_value = [
            SimpleNamespace(
                filename='Oficio_001.pdf',
                st_mode=stat.S_IFREG,
                st_mtime=200,
            ),
            SimpleNamespace(
                filename='Oficio_002.PDF',
                st_mode=stat.S_IFREG,
                st_mtime=100,
            ),
            SimpleNamespace(
                filename='subcarpeta',
                st_mode=stat.S_IFDIR,
                st_mtime=300,
            ),
            SimpleNamespace(
                filename='notas.txt',
                st_mode=stat.S_IFREG,
                st_mtime=400,
            ),
        ]
        settings = {
            'host': 'sftp.example.org',
            'port': 22,
            'username': 'user',
            'password': 'password',
            'remote_dir': '/srv/oficios',
            'host_key_fingerprint': f'SHA256:{fingerprint}',
        }

        with patch(
            'controller.sftp_storage.paramiko.Transport',
            return_value=transport,
        ), patch(
            'controller.sftp_storage.paramiko.SFTPClient.from_transport',
            return_value=sftp,
        ):
            files = listar_archivos_servidor(settings)

        self.assertEqual(
            [file['nombre'] for file in files],
            ['Oficio_001.pdf', 'Oficio_002.PDF'],
        )
        self.assertEqual(files[0]['ruta'], '/srv/oficios/Oficio_001.pdf')
        sftp.listdir_attr.assert_called_once_with('/srv/oficios')
        sftp.close.assert_called_once()
        transport.close.assert_called_once()

    def test_server_pdf_cache_uses_safe_server_filename(self):
        with patch(
            'controller.sftp_storage.user_data_dir',
            return_value=Path('C:/user-data'),
        ):
            cached = ruta_cache_pdf_servidor(
                'Oficio_IPN_CVDRD_001.pdf')

        self.assertEqual(
            cached,
            Path('C:/user-data/pdf_servidor/Oficio_IPN_CVDRD_001.pdf'),
        )

    def test_server_attachment_cache_preserves_supported_extension(self):
        with patch(
            'controller.sftp_storage.user_data_dir',
            return_value=Path('C:/user-data'),
        ):
            cached = ruta_cache_adjunto_servidor('Aprobado_001.docx')

        self.assertEqual(
            cached,
            Path('C:/user-data/adjuntos_servidor/Aprobado_001.docx'),
        )


if __name__ == '__main__':
    unittest.main()
