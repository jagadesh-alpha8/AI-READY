"""Browser-bound Drive consent and per-job, short-lived bearer credentials."""
import base64
import hashlib
import secrets
import time
from urllib.parse import urlencode

import requests
from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.db import transaction
from django.utils.crypto import salted_hmac
from django.http import HttpResponse
from django.views.decorators.http import require_GET
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import CanContribute
from .exceptions import PermanentDriveImportError, RecoverableDriveImportError
from .models import DriveConnection

SCOPE = 'https://www.googleapis.com/auth/drive.readonly'
COOKIE = 'drive_consent'
RECONNECT = 'Google Drive authorization expired or was removed. Reconnect Drive and resume.'


def configured():
    return bool(settings.GOOGLE_DRIVE_CLIENT_ID and settings.GOOGLE_DRIVE_CLIENT_SECRET
                and settings.GOOGLE_DRIVE_REDIRECT_URI)


def cipher():
    # Use separate key material from the database and bind to this client.
    key = salted_hmac('drive-refresh-v1', settings.GOOGLE_DRIVE_CLIENT_SECRET,
                              algorithm='sha256').digest()
    return Fernet(base64.urlsafe_b64encode(key))


def exchange(**grant):
    try:
        response = requests.post('https://oauth2.googleapis.com/token', data={
            'client_id': settings.GOOGLE_DRIVE_CLIENT_ID,
            'client_secret': settings.GOOGLE_DRIVE_CLIENT_SECRET, **grant,
        }, timeout=20, allow_redirects=False)
        if response.status_code == 429 or response.status_code >= 500:
            raise RecoverableDriveImportError('Google authorization temporarily unavailable.')
        if response.status_code != 200:
            raise PermanentDriveImportError(RECONNECT)
        return response.json()
    except (requests.RequestException, ValueError):
        raise RecoverableDriveImportError('Could not contact Google authorization.') from None


class ConnectionView(APIView):
    permission_classes = [CanContribute]

    def get(self, request):
        return Response({'enabled': configured(), 'connected': configured() and
                         DriveConnection.objects.filter(user=request.user).exists()})

    def delete(self, request):
        DriveConnection.objects.filter(user=request.user).delete()
        response = Response(status=204)
        response.delete_cookie(COOKIE)
        return response

    def post(self, request):
        if not configured():
            return Response({'detail': 'Drive OAuth is not configured.'}, status=503)
        state = secrets.token_urlsafe(32)
        verifier = secrets.token_urlsafe(48)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip('=')
        params = dict(client_id=settings.GOOGLE_DRIVE_CLIENT_ID, response_type='code',
                      redirect_uri=settings.GOOGLE_DRIVE_REDIRECT_URI, scope=SCOPE, state=state,
                      access_type='offline', prompt='consent select_account',
                      code_challenge=challenge, code_challenge_method='S256')
        response = Response({'url': 'https://accounts.google.com/o/oauth2/v2/auth?' + urlencode(params)})
        response.set_signed_cookie(COOKIE, f'{request.user.pk}:{state}:{verifier}', max_age=600,
                                   httponly=True, samesite='Lax',
                                   secure=settings.GOOGLE_DRIVE_REDIRECT_URI.startswith('https:'))
        return response


@require_GET
def callback(request):
    def finish(message, status=400):
        response = HttpResponse(message, status=status, content_type='text/plain')
        response['Cache-Control'] = 'no-store'
        response['Referrer-Policy'] = 'no-referrer'
        response.delete_cookie(COOKIE)
        return response

    session = request.get_signed_cookie(COOKIE, default='', max_age=600).split(':')
    if (not configured() or len(session) != 3 or not request.GET.get('code')
            or not secrets.compare_digest(session[1].encode(), request.GET.get('state', '').encode())):
        return finish('Connection cancelled or expired. Close this tab and try again.')
    try:
        data = exchange(grant_type='authorization_code', code=request.GET['code'],
                        code_verifier=session[2], redirect_uri=settings.GOOGLE_DRIVE_REDIRECT_URI)
    except (PermanentDriveImportError, RecoverableDriveImportError):
        return finish('Google authorization failed. Check the OAuth configuration and try again.')
    if not data.get('refresh_token') or SCOPE not in data.get('scope', '').split():
        return finish('Drive read permission and offline access are required. Please reconnect.')
    encrypted = cipher().encrypt(data['refresh_token'].encode()).decode()
    with transaction.atomic():
        DriveConnection.objects.filter(user_id=session[0]).delete()
        DriveConnection.objects.create(user_id=session[0], encrypted_refresh=encrypted)
    return finish('Google Drive connected. Close this tab and return to your documents.', 200)


class DriveBearer:
    def __init__(self, job):
        self.connection = job.connection_id
        self.owner = job.created_by_id
        self.expires = 0

    def headers(self):
        if self.expires and not DriveConnection.objects.filter(
                pk=self.connection, user_id=self.owner, user__is_active=True).exists():
            raise PermanentDriveImportError(RECONNECT)
        if time.monotonic() >= self.expires:
            try:
                if not configured():
                    raise PermanentDriveImportError(RECONNECT)
                row = DriveConnection.objects.get(pk=self.connection, user_id=self.owner, user__is_active=True)
                refresh = cipher().decrypt(row.encrypted_refresh.encode()).decode()
                data = exchange(grant_type='refresh_token', refresh_token=refresh)
                self.token = data['access_token']
                self.expires = time.monotonic() + int(data['expires_in']) - 90
            except (DriveConnection.DoesNotExist, InvalidToken, KeyError, ValueError):
                raise PermanentDriveImportError(RECONNECT) from None
        return {'Authorization': 'Bearer ' + self.token}
