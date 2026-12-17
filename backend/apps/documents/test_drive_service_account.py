"""Link-shared Drive imports read as InGage's Google service account (17 Dec 2026).

Anonymous API-key downloads were blocked by Google as automated traffic after ~179 files; signed-in requests are not.
"""
import base64
import json
from unittest.mock import patch

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from django.test import SimpleTestCase, override_settings
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.institutions.models import Institution
from apps.sprints.models import Sprint

from .drive_import import DRIVE_API_BASE, download_drive_file
from .drive_service_account import (
    METADATA_TOKEN_URL, VM_UNAUTHORIZED, MetadataBearer, ServiceAccountBearer, UNAUTHORIZED, load_key,
    service_account_credential,
)
from .exceptions import RecoverableDriveImportError
from .exceptions import PermanentDriveImportError
from .models import Document, DriveImportJob

PASSWORD = 'Str0ng!Passw0rd'
_PRIVATE = rsa.generate_private_key(public_exponent=65537, key_size=2048)
KEY = {
    'type': 'service_account', 'client_email': 'drive-import@ingage-test.iam.gserviceaccount.com',
    'token_uri': 'https://oauth2.googleapis.com/token',
    'private_key': _PRIVATE.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                          serialization.NoEncryption()).decode(),
}
KEY_JSON = json.dumps(KEY)


class _Response:
    def __init__(self, status_code=200, json_data=None, content=b'', text=''):
        self.status_code, self._json, self.content, self.text = status_code, json_data or {}, content, text

    def json(self):
        return self._json


def _token_ok(*_args, **_kwargs):
    return _Response(200, {'access_token': 'sa-token', 'expires_in': 3600})


def _unb64(part):
    return base64.urlsafe_b64decode(part + '=' * (-len(part) % 4))


class LoadKeyTests(SimpleTestCase):
    @override_settings(GOOGLE_DRIVE_SERVICE_ACCOUNT_JSON='', GOOGLE_DRIVE_SERVICE_ACCOUNT_FILE='')
    def test_nothing_configured_means_no_service_account(self):
        self.assertIsNone(load_key())
        self.assertIsNone(service_account_credential())

    def test_raw_and_base64_json_are_both_accepted(self):
        for value in (KEY_JSON, base64.b64encode(KEY_JSON.encode()).decode()):
            with self.subTest(value=value[:10]), override_settings(GOOGLE_DRIVE_SERVICE_ACCOUNT_JSON=value):
                self.assertEqual(load_key()['client_email'], KEY['client_email'])

    def test_key_file_path_is_read(self):
        import tempfile
        with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False, encoding='utf-8') as handle:
            handle.write(KEY_JSON)
        with override_settings(GOOGLE_DRIVE_SERVICE_ACCOUNT_JSON='', GOOGLE_DRIVE_SERVICE_ACCOUNT_FILE=handle.name):
            self.assertEqual(load_key()['client_email'], KEY['client_email'])

    def test_a_set_but_broken_key_is_an_error_not_a_silent_fallback(self):
        for value in ('{"type": "authorized_user"}', 'not-json-or-base64!'):
            with self.subTest(value=value), override_settings(GOOGLE_DRIVE_SERVICE_ACCOUNT_JSON=value):
                with self.assertRaises(PermanentDriveImportError):
                    load_key()


class ServiceAccountBearerTests(SimpleTestCase):
    @patch('apps.documents.drive_service_account.requests.post', side_effect=_token_ok)
    def test_signs_a_valid_jwt_and_caches_the_token(self, post):
        bearer = ServiceAccountBearer(KEY)
        self.assertEqual(bearer.headers(), {'Authorization': 'Bearer sa-token'})
        self.assertEqual(bearer.headers(), {'Authorization': 'Bearer sa-token'})
        self.assertEqual(post.call_count, 1)  # cached until it nears expiry
        data = post.call_args.kwargs['data']
        self.assertEqual(data['grant_type'], 'urn:ietf:params:oauth:grant-type:jwt-bearer')
        header, claims, signature = data['assertion'].split('.')
        _PRIVATE.public_key().verify(_unb64(signature), f'{header}.{claims}'.encode(),
                                     padding.PKCS1v15(), hashes.SHA256())
        claims = json.loads(_unb64(claims))
        self.assertEqual(claims['iss'], KEY['client_email'])
        self.assertEqual(claims['scope'], 'https://www.googleapis.com/auth/drive.readonly')
        self.assertEqual(claims['aud'], KEY['token_uri'])

    @patch('apps.documents.drive_service_account.requests.post',
           return_value=_Response(400, {'error': 'invalid_grant'}))
    def test_rejected_key_says_so(self, _post):
        with self.assertRaisesMessage(PermanentDriveImportError, UNAUTHORIZED):
            ServiceAccountBearer(KEY).headers()

    @patch('apps.documents.drive_service_account.requests.post', side_effect=_token_ok)
    @patch('apps.documents.drive_import.requests.get')
    def test_downloads_are_signed_in_and_carry_no_api_key(self, get, _post):
        get.return_value = _Response(200, content=b'%PDF-1.4 x')
        download_drive_file({'id': 'f1', 'name': 'a.pdf', 'mimeType': 'application/pdf'}, ServiceAccountBearer(KEY))
        self.assertEqual(get.call_args.kwargs['headers'], {'Authorization': 'Bearer sa-token'})
        self.assertNotIn('key', get.call_args.kwargs['params'])

    @patch('apps.documents.drive_service_account.requests.post', side_effect=_token_ok)
    @patch('apps.documents.drive_import.requests.get', return_value=_Response(401, text='nope'))
    def test_401_names_the_service_account_not_a_user_reconnect(self, _get, _post):
        with self.assertRaisesMessage(PermanentDriveImportError, UNAUTHORIZED):
            download_drive_file({'id': 'f1', 'name': 'a.pdf', 'mimeType': 'application/pdf'},
                                ServiceAccountBearer(KEY))


def _drive(headers_seen):
    def fake_get(url, params=None, timeout=None, headers=None):
        headers_seen.append((headers or {}).get('Authorization'))
        if 'key' in (params or {}):
            return _Response(403, text='We\'re sorry... automated queries')  # what anonymous requests got
        if url == f'{DRIVE_API_BASE}/files':
            return _Response(200, {'files': [{'id': 'f1', 'name': 'a.pdf', 'mimeType': 'application/pdf'},
                                             {'id': 'f2', 'name': 'b.pdf', 'mimeType': 'application/pdf'}]})
        return _Response(200, content=b'%PDF-1.4 ' + url.rsplit('/', 1)[-1].encode())
    return fake_get


@override_settings(CELERY_TASK_ALWAYS_EAGER=True, CELERY_TASK_EAGER_PROPAGATES=True, GOOGLE_DRIVE_API_KEY='test-key',
                   GOOGLE_DRIVE_SERVICE_ACCOUNT_JSON=KEY_JSON)
@patch('apps.documents.tasks.sleep')
@patch('apps.documents.drive_service_account.requests.post', side_effect=_token_ok)
class ServiceAccountImportTests(APITestCase):
    def setUp(self):
        institution = Institution.objects.create(name='Hindustan', city='Chennai', state='TN')
        self.user = User.objects.create_user(email='iqac@test.edu', username='iqac', password=PASSWORD,
                                             first_name='T', last_name='U', role=User.Role.IQAC_COORDINATOR,
                                             institution=institution)
        self.sprint = Sprint.objects.create(institution=institution, mode=Sprint.SprintMode.VERIFIED_CRI)
        login = self.client.post('/api/v1/auth/login/', {'email': self.user.email, 'password': PASSWORD})
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {login.data["access_token"]}')
        self.url = f'/api/v1/sprints/{self.sprint.id}/drive-import-jobs/'

    def test_link_import_uses_the_service_account_not_the_api_key(self, _post, _sleep):
        seen = []
        with patch('apps.documents.drive_import.requests.get', side_effect=_drive(seen)):
            response = self.client.post(self.url, {'drive_url': 'https://drive.google.com/drive/folders/abc123folder'})
        job = DriveImportJob.objects.get(pk=response.data['id'])
        self.assertEqual(job.status, DriveImportJob.Status.COMPLETED, job.error_message)
        self.assertIsNone(job.connection_id)
        self.assertEqual(job.files_imported, 2)
        self.assertTrue(seen and all(h == 'Bearer sa-token' for h in seen))
        self.assertEqual(Document.objects.filter(sprint=self.sprint).count(), 2)

    def test_a_stopped_link_import_resumes_without_a_google_connection(self, _post, _sleep):
        job = DriveImportJob.objects.create(sprint=self.sprint, created_by=self.user, status='cancelled',
                                            drive_url='https://drive.google.com/drive/folders/abc123folder')
        with patch('apps.documents.drive_import.requests.get', side_effect=_drive([])):
            response = self.client.post(f'{self.url}{job.id}/resume')
        self.assertEqual(response.status_code, 201, response.data)
        job.refresh_from_db()
        self.assertEqual(job.status, DriveImportJob.Status.COMPLETED, job.error_message)
        self.assertIsNone(job.connection_id)
        self.assertEqual(job.files_imported, 2)


def _vm_token(*_args, **_kwargs):
    return _Response(200, {'access_token': 'vm-token', 'expires_in': 3599, 'token_type': 'Bearer'})


class MetadataBearerTests(SimpleTestCase):
    """Keyless: the VM's own account, because key files are blocked by the org policy."""

    @override_settings(GOOGLE_DRIVE_SERVICE_ACCOUNT_JSON='', GOOGLE_DRIVE_SERVICE_ACCOUNT_FILE='',
                       GOOGLE_DRIVE_USE_VM_CREDENTIALS=True)
    def test_vm_credentials_are_used_when_no_key_is_set(self):
        self.assertIsInstance(service_account_credential(), MetadataBearer)

    @override_settings(GOOGLE_DRIVE_SERVICE_ACCOUNT_JSON=KEY_JSON, GOOGLE_DRIVE_USE_VM_CREDENTIALS=True)
    def test_a_configured_key_still_wins(self):
        self.assertIsInstance(service_account_credential(), ServiceAccountBearer)

    @override_settings(GOOGLE_DRIVE_SERVICE_ACCOUNT_JSON='', GOOGLE_DRIVE_SERVICE_ACCOUNT_FILE='',
                       GOOGLE_DRIVE_USE_VM_CREDENTIALS=False)
    def test_off_by_default_so_the_api_key_fallback_is_unchanged(self):
        self.assertIsNone(service_account_credential())

    @patch('apps.documents.drive_service_account.requests.get', side_effect=_vm_token)
    def test_asks_the_metadata_server_and_caches_the_token(self, get):
        bearer = MetadataBearer()
        self.assertEqual(bearer.headers(), {'Authorization': 'Bearer vm-token'})
        self.assertEqual(bearer.headers(), {'Authorization': 'Bearer vm-token'})
        self.assertEqual(get.call_count, 1)
        self.assertEqual(get.call_args.args[0], METADATA_TOKEN_URL)
        self.assertEqual(get.call_args.kwargs['headers'], {'Metadata-Flavor': 'Google'})

    def test_metadata_server_outages_are_retried_and_refusals_are_not(self):
        import requests as real_requests
        cases = [
            (real_requests.ConnectionError('no metadata server'), RecoverableDriveImportError),
            (_Response(503), RecoverableDriveImportError),
            (_Response(404, {}), PermanentDriveImportError),
        ]
        for outcome, error in cases:
            kwargs = {'side_effect': outcome} if isinstance(outcome, Exception) else {'return_value': outcome}
            with self.subTest(outcome=outcome), \
                    patch('apps.documents.drive_service_account.requests.get', **kwargs):
                with self.assertRaises(error):
                    MetadataBearer().headers()

    @patch('apps.documents.drive_import.requests.get', return_value=_Response(401, text='nope'))
    def test_401_names_the_vm_access(self, _get):
        bearer = MetadataBearer()
        with patch.object(MetadataBearer, '_refresh', lambda self: setattr(self, '_token', 'vm-token') or
                          setattr(self, '_expires', float('inf'))):
            with self.assertRaisesMessage(PermanentDriveImportError, VM_UNAUTHORIZED):
                download_drive_file({'id': 'f1', 'name': 'a.pdf', 'mimeType': 'application/pdf'}, bearer)


@override_settings(CELERY_TASK_ALWAYS_EAGER=True, CELERY_TASK_EAGER_PROPAGATES=True, GOOGLE_DRIVE_API_KEY='test-key',
                   GOOGLE_DRIVE_SERVICE_ACCOUNT_JSON='', GOOGLE_DRIVE_SERVICE_ACCOUNT_FILE='',
                   GOOGLE_DRIVE_USE_VM_CREDENTIALS=True)
@patch('apps.documents.tasks.sleep')
class VmCredentialImportTests(APITestCase):
    def setUp(self):
        institution = Institution.objects.create(name='Hindustan', city='Chennai', state='TN')
        self.user = User.objects.create_user(email='iqac@test.edu', username='iqac', password=PASSWORD,
                                             first_name='T', last_name='U', role=User.Role.IQAC_COORDINATOR,
                                             institution=institution)
        self.sprint = Sprint.objects.create(institution=institution, mode=Sprint.SprintMode.VERIFIED_CRI)
        login = self.client.post('/api/v1/auth/login/', {'email': self.user.email, 'password': PASSWORD})
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {login.data["access_token"]}')
        self.url = f'/api/v1/sprints/{self.sprint.id}/drive-import-jobs/'

    def test_link_import_reads_as_the_vm_not_with_the_api_key(self, _sleep):
        seen = []
        drive = _drive(seen)

        def fake_get(url, params=None, timeout=None, headers=None, **kwargs):
            if url == METADATA_TOKEN_URL:  # requests.get is one object, patched for both modules
                return _vm_token()
            return drive(url, params=params, timeout=timeout, headers=headers)

        with patch('apps.documents.drive_import.requests.get', side_effect=fake_get):
            response = self.client.post(self.url, {'drive_url': 'https://drive.google.com/drive/folders/abc123folder'})
        job = DriveImportJob.objects.get(pk=response.data['id'])
        self.assertEqual(job.status, DriveImportJob.Status.COMPLETED, job.error_message)
        self.assertIsNone(job.connection_id)
        self.assertEqual(job.files_imported, 2)
        self.assertTrue(seen and all(h == 'Bearer vm-token' for h in seen))
