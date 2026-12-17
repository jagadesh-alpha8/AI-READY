"""Read link-shared Drive folders as InGage's own Google service account.

Anonymous API-key downloads from a cloud server are cut off by Google's automated-traffic block after roughly
150-200 files (17 Dec 2026: the Hindustan import stopped at 179 with HTTP 403). Requests signed in as a service
account are not anonymous, so that block does not apply, and nobody has to sign in: a college still shares its folder
as "Anyone with the link can view" and pastes the link. No consent screen, so no Google app verification either.

Configure one of:
- GOOGLE_DRIVE_SERVICE_ACCOUNT_JSON: the key file's JSON, or that JSON base64-encoded (one line, for an env file);
- GOOGLE_DRIVE_SERVICE_ACCOUNT_FILE: a path to the key file inside the container.
When neither is set, imports fall back to GOOGLE_DRIVE_API_KEY as before.

Key files are blocked in InGage's Google Cloud organisation (iam.disableServiceAccountKeyCreation), so production
uses the keyless route instead: GOOGLE_DRIVE_USE_VM_CREDENTIALS=true makes the server ask the Compute Engine metadata
server for the VM's own service-account token (the AIOS2 VM was given the drive.readonly scope on 17 Dec 2026).
"""
import base64
import json
import threading
import time

import requests
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
from django.conf import settings

from .exceptions import PermanentDriveImportError, RecoverableDriveImportError

SCOPE = 'https://www.googleapis.com/auth/drive.readonly'
TOKEN_URI = 'https://oauth2.googleapis.com/token'
METADATA_TOKEN_URL = ('http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/token')
VM_UNAUTHORIZED = ('Google rejected the server VM\'s Drive access. Check that the VM has the drive.readonly scope and '
                   'that the Google Drive API is enabled in its project.')
UNAUTHORIZED = ('Google rejected the server\'s Drive service account. Check GOOGLE_DRIVE_SERVICE_ACCOUNT_* and that '
                'the Google Drive API is enabled in its project.')


def _b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b'=').decode()


def load_key():
    """The service-account key as a dict, or None when none is configured. A key that is set but unreadable is a
    configuration error, raised rather than silently falling back to anonymous downloads."""
    raw = (getattr(settings, 'GOOGLE_DRIVE_SERVICE_ACCOUNT_JSON', '') or '').strip()
    path = (getattr(settings, 'GOOGLE_DRIVE_SERVICE_ACCOUNT_FILE', '') or '').strip()
    if not raw and not path:
        return None
    try:
        if not raw:
            with open(path, encoding='utf-8') as handle:
                raw = handle.read()
        if not raw.lstrip().startswith('{'):
            raw = base64.b64decode(raw).decode('utf-8')
        key = json.loads(raw)
        if key.get('type') != 'service_account' or not key.get('client_email') or not key.get('private_key'):
            raise ValueError('not a service-account key')
        return key
    except (OSError, ValueError, UnicodeDecodeError) as exc:
        raise PermanentDriveImportError(
            f'The Drive service-account key on the server could not be read ({exc.__class__.__name__}). '
            'Contact your administrator.',
        ) from None


class ServiceAccountBearer:
    """Short-lived bearer tokens for the service account, shared safely by the scan's listing threads."""

    unauthorized_message = UNAUTHORIZED

    def __init__(self, key):
        self.email = key['client_email']
        self.token_uri = key.get('token_uri') or TOKEN_URI
        self._private_key = serialization.load_pem_private_key(key['private_key'].encode(), password=None)
        self._lock = threading.Lock()
        self._token = ''
        self._expires = 0.0

    def _assertion(self):
        now = int(time.time())
        header = _b64(json.dumps({'alg': 'RS256', 'typ': 'JWT'}).encode())
        claims = _b64(json.dumps({'iss': self.email, 'scope': SCOPE, 'aud': self.token_uri,
                                  'iat': now, 'exp': now + 3600}).encode())
        signing_input = f'{header}.{claims}'.encode()
        signature = self._private_key.sign(signing_input, padding.PKCS1v15(), hashes.SHA256())
        return f'{header}.{claims}.{_b64(signature)}'

    def _refresh(self):
        try:
            response = requests.post(self.token_uri, data={
                'grant_type': 'urn:ietf:params:oauth:grant-type:jwt-bearer', 'assertion': self._assertion(),
            }, timeout=20, allow_redirects=False)
        except requests.RequestException:
            raise RecoverableDriveImportError('Could not contact Google to sign in the Drive service account.') from None
        if response.status_code == 429 or response.status_code >= 500:
            raise RecoverableDriveImportError('Google sign-in for the Drive service account is temporarily unavailable.')
        try:
            data = response.json()
            token, lifetime = data['access_token'], int(data.get('expires_in', 3600))
        except (ValueError, KeyError, TypeError):
            raise PermanentDriveImportError(UNAUTHORIZED) from None
        if response.status_code != 200:
            raise PermanentDriveImportError(UNAUTHORIZED)
        self._token = token
        self._expires = time.monotonic() + lifetime - 120

    def headers(self):
        with self._lock:
            if not self._token or time.monotonic() >= self._expires:
                self._refresh()
            return {'Authorization': 'Bearer ' + self._token}


class MetadataBearer:
    """Bearer tokens for the Compute Engine VM's own service account, from the metadata server: no key file."""

    unauthorized_message = VM_UNAUTHORIZED

    def __init__(self):
        self._lock = threading.Lock()
        self._token = ''
        self._expires = 0.0

    def _refresh(self):
        try:
            response = requests.get(METADATA_TOKEN_URL, headers={'Metadata-Flavor': 'Google'}, timeout=10,
                                    allow_redirects=False)
        except requests.RequestException:
            raise RecoverableDriveImportError('Could not reach the server VM\'s Google token service.') from None
        if response.status_code == 429 or response.status_code >= 500:
            raise RecoverableDriveImportError('The server VM\'s Google token service is temporarily unavailable.')
        try:
            data = response.json()
            token, lifetime = data['access_token'], int(data.get('expires_in', 3600))
        except (ValueError, KeyError, TypeError):
            raise PermanentDriveImportError(VM_UNAUTHORIZED) from None
        if response.status_code != 200 or not token:
            raise PermanentDriveImportError(VM_UNAUTHORIZED)
        self._token = token
        self._expires = time.monotonic() + max(lifetime - 120, 30)

    def headers(self):
        with self._lock:
            if not self._token or time.monotonic() >= self._expires:
                self._refresh()
            return {'Authorization': 'Bearer ' + self._token}


def service_account_credential():
    """A ServiceAccountBearer when a key is configured, else the VM's own account when
    GOOGLE_DRIVE_USE_VM_CREDENTIALS is on, else None (the caller falls back to the API key)."""
    key = load_key()
    if key:
        return ServiceAccountBearer(key)
    if getattr(settings, 'GOOGLE_DRIVE_USE_VM_CREDENTIALS', False):
        return MetadataBearer()
    return None
