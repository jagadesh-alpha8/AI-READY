import os
import re
import time
from concurrent.futures import ThreadPoolExecutor

import requests

from .constants import ALLOWED_UPLOAD_EXTENSIONS, DRIVE_IMPORT_CHECKLIST
from .exceptions import PermanentDriveImportError, RecoverableDriveImportError

DRIVE_API_BASE = 'https://www.googleapis.com/drive/v3'
_LIST_TIMEOUT = 30
_DOWNLOAD_TIMEOUT = 60
#: Tries per file download when the failure is recoverable, waiting _DOWNLOAD_RETRY_SECONDS x attempt between.
_DOWNLOAD_ATTEMPTS = 3
_DOWNLOAD_RETRY_SECONDS = 5
_sleep = time.sleep  # replaced in tests

#: Native Google Workspace types have no raw binary -- export to a real file
#: format instead, mapped to something ALLOWED_UPLOAD_EXTENSIONS accepts.
_EXPORT_MIME_MAP = {
    'application/vnd.google-apps.document': ('application/pdf', '.pdf'),
    'application/vnd.google-apps.spreadsheet': (
        'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', '.xlsx',
    ),
    'application/vnd.google-apps.presentation': ('application/pdf', '.pdf'),
}

_FOLDER_ID_RE = re.compile(r'/folders/([a-zA-Z0-9_-]+)')
_BARE_ID_RE = re.compile(r'^[a-zA-Z0-9_-]{10,}$')
_FOLDER_MIME_TYPE = 'application/vnd.google-apps.folder'


def parse_drive_folder_id(url):
    """Accepts .../drive/folders/<id>, .../drive/u/0/folders/<id>, or a bare
    folder ID. Raises PermanentDriveImportError if nothing recognizable is
    found -- a malformed link will never become valid on retry."""
    url = (url or '').strip()
    match = _FOLDER_ID_RE.search(url)
    if match:
        return match.group(1)
    if _BARE_ID_RE.match(url):
        return url
    raise PermanentDriveImportError(
        'Could not find a Drive folder ID in this link. Paste a folder link like '
        'https://drive.google.com/drive/folders/<id>, or the bare folder ID.',
    )


def _drive_get(url, params, timeout):
    # `key` is an API key (anonymous) or a bearer credential: a connected user's (drive_oauth.DriveBearer) or InGage's
    # service account (drive_service_account.ServiceAccountBearer). Signed-in requests avoid Google's
    # automated-traffic block on anonymous downloads.
    credential = params['key']
    if not hasattr(credential, 'headers'):
        return requests.get(url, params=params, timeout=timeout)
    params = {k: v for k, v in params.items() if k != 'key'}
    response = requests.get(url, params=params, headers=credential.headers(), timeout=timeout)
    if response.status_code == 401:
        from .drive_oauth import RECONNECT
        raise PermanentDriveImportError(getattr(credential, 'unauthorized_message', RECONNECT))
    return response


def _list_one_folder(folder_id, folder_path, api_key, max_files, *, require_complete=False):
    """One folder's immediate contents, paging until exhausted or `max_files`.

    Returns `(files, subfolders)` where each file dict gains a `folder_path`
    ('' for the root folder, 'Reports/2024' for a nested one) and each
    subfolder is an `(id, path)` pair. Pure I/O over a single folder, so a
    whole level of the tree can be fetched concurrently.
    """
    files = []
    subfolders = []
    page_token = None
    seen_page_tokens = set()

    while len(files) < max_files:
        params = {
            'q': f"'{folder_id}' in parents and trashed=false",
            'fields': 'nextPageToken,incompleteSearch,files(id,name,mimeType,size)',
            # Fixed page size. This used to be `min(100, max_files - len(files))`
            # against the GLOBAL running total, which shrank as the walk filled
            # up: at 199 of 200 files it asked for one record per round trip.
            # The global cap is applied once, after the walk.
            'pageSize': min(100, max_files),
            'key': api_key,
        }
        if page_token:
            params['pageToken'] = page_token
        try:
            resp = _drive_get(f'{DRIVE_API_BASE}/files', params=params, timeout=_LIST_TIMEOUT)
        except requests.RequestException as exc:
            raise RecoverableDriveImportError('Network error listing Drive folder.') from exc

        _raise_for_drive_status(resp, context='listing the folder')
        payload = resp.json()
        if require_complete and payload.get('incompleteSearch'):
            raise RecoverableDriveImportError(
                'Google Drive reported an incomplete folder search. '
                'No files were imported by this scan. Retry the scan.'
            )
        for entry in payload.get('files', []):
            if entry.get('mimeType') == _FOLDER_MIME_TYPE:
                child_path = f"{folder_path}/{entry['name']}" if folder_path else entry['name']
                subfolders.append((entry['id'], child_path))
            else:
                files.append({**entry, 'folder_path': folder_path})

        page_token = payload.get('nextPageToken')
        if not page_token:
            break
        if page_token in seen_page_tokens:
            raise RecoverableDriveImportError(
                'Google Drive repeated a folder page token. Retry the scan.'
            )
        seen_page_tokens.add(page_token)

    return files, subfolders


def list_drive_folder_files(
    folder_id, api_key, max_files, max_folders=200, *, stop_when=None, max_workers=8,
    require_complete=False,
):
    """Return up to `max_files` {id, name, mimeType, size, folder_path} dicts
    for non-trashed files in `folder_id` itself AND anywhere under it, walking subfolders
    breadth-first. `max_folders` bounds how many folders total get walked, as
    a safety cap against a huge or deeply-nested tree; `visited` guards
    against revisiting a folder reachable through more than one path.

    **A whole level is fetched concurrently.** The walk used to be strictly
    serial — one HTTP round trip per folder, waiting for each before starting
    the next — so a tree of thirty folders cost thirty round trips end to end.
    Folders within a level are independent, so they go out together.

    Ordering is preserved regardless of which request finishes first: results
    are gathered in submission order, not completion order. That matters
    because the caller claims a checklist slot with the *first* matching
    filename, so a reordered listing would silently change which file wins.

    `stop_when`: optional predicate over the files found so far. When it
    returns True the walk stops immediately — the importer uses it to stop
    once every checklist slot is filled, rather than walking a 200-folder
    Drive to find twelve documents it already has.

    With `require_complete=True`, exceedance raises before the caller imports
    anything; exact-cap results still check pending folders and provider pages.
    """
    if not api_key:
        raise PermanentDriveImportError('GOOGLE_DRIVE_API_KEY is not configured on the server.')
    if max_files < 1 or max_folders < 1:
        raise PermanentDriveImportError('Drive scan file and folder limits must be positive.')
    if require_complete and stop_when is not None:
        raise ValueError('A complete scan cannot use an early-stop predicate.')

    files = []
    visited = set()
    level = [(folder_id, '')]

    while level and (require_complete or (len(files) < max_files and len(visited) < max_folders)):
        # Respect max_folders across the level, not just per folder.
        budget = max_folders - len(visited)
        if require_complete and len({fid for fid, _ in level} - visited) > budget:
            raise PermanentDriveImportError(
                f'Drive scan exceeded GOOGLE_DRIVE_IMPORT_MAX_FOLDERS={max_folders}. '
                'No files were imported by this scan. Increase the limit and retry.'
            )
        current = []
        for fid, path in level:
            if fid not in visited and len(current) < budget:
                visited.add(fid)
                current.append((fid, path))
        if not current:
            break

        scan_limit = max_files + 1 if require_complete else max_files
        if len(current) == 1 or max_workers == 1:
            results = [_list_one_folder(fid, path, api_key, scan_limit, require_complete=require_complete)
                       for fid, path in current]
        else:
            with ThreadPoolExecutor(max_workers=min(max_workers, len(current))) as pool:
                # `map` yields in submission order, so the walk stays
                # deterministic even though the requests race.
                results = list(pool.map(
                    lambda node: _list_one_folder(node[0], node[1], api_key, scan_limit,
                                                  require_complete=require_complete), current,
                ))

        next_level = []
        for folder_files, subfolders in results:
            files.extend(folder_files)
            next_level.extend(subfolders)
        if require_complete and len(files) > max_files:
            raise PermanentDriveImportError(
                f'Drive scan exceeded GOOGLE_DRIVE_IMPORT_MAX_FILES={max_files}. '
                'No files were imported by this scan. Increase the limit and retry.'
            )

        if stop_when is not None and stop_when(files):
            break

        level = next_level

    return files[:max_files]


def is_importable(file_meta):
    """Cheap pre-download check: can this file possibly pass the upload
    extension allowlist? Workspace types are judged by their export format,
    everything else by the extension on its Drive filename. Lets the importer
    skip a folder's .txt/.mp4/etc. without pulling their bytes first."""
    mime_type = file_meta.get('mimeType', '')
    if mime_type in _EXPORT_MIME_MAP:
        return True
    if mime_type.startswith('application/vnd.google-apps.'):
        return False
    return os.path.splitext(file_meta['name'])[1].lower() in ALLOWED_UPLOAD_EXTENSIONS


def download_drive_file(file_meta, api_key):
    """Return (content_bytes, filename_with_extension, mime_type) for one
    Drive file. Native Google Workspace types (Docs/Sheets/Slides) are
    exported to an allowed format; everything else is downloaded as-is via
    alt=media. Raises PermanentDriveImportError for an unsupported Google
    Workspace type (e.g. Forms/Drawings) that has no sensible export."""
    file_id = file_meta['id']
    mime_type = file_meta.get('mimeType', '')
    name = file_meta['name']

    if mime_type in _EXPORT_MIME_MAP:
        export_mime, ext = _EXPORT_MIME_MAP[mime_type]
        url = f'{DRIVE_API_BASE}/files/{file_id}/export'
        params = {'mimeType': export_mime, 'key': api_key}
        out_name = name if name.lower().endswith(ext) else f'{name}{ext}'
        out_mime = export_mime
    elif mime_type.startswith('application/vnd.google-apps.'):
        raise PermanentDriveImportError(
            f"'{name}' is a Google Workspace file type ({mime_type}) with no supported export format.",
        )
    else:
        url = f'{DRIVE_API_BASE}/files/{file_id}'
        params = {'alt': 'media', 'key': api_key}
        out_name = name
        out_mime = mime_type or 'application/octet-stream'

    # A recoverable failure (network error, rate limit, Google's automated-traffic block, a 5xx) is
    # retried a couple of times with a growing pause before the file is given up on.
    for attempt in range(1, _DOWNLOAD_ATTEMPTS + 1):
        try:
            try:
                resp = _drive_get(url, params=params, timeout=_DOWNLOAD_TIMEOUT)
            except requests.RequestException as exc:
                raise RecoverableDriveImportError(f"Network error downloading '{name}'.") from exc
            _raise_for_drive_status(resp, context=f"downloading '{name}'")
            return resp.content, out_name, out_mime
        except RecoverableDriveImportError:
            if attempt == _DOWNLOAD_ATTEMPTS:
                raise
            _sleep(_DOWNLOAD_RETRY_SECONDS * attempt)


_SHARING_HINT = 'Confirm the folder is shared as "Anyone with the link — Viewer".'
_KEY_HINT = ('Check GOOGLE_DRIVE_API_KEY on the server: it may be invalid, restricted to other apps or '
             'addresses, or the Drive API may not be enabled for it.')
#: What to do about Google's own error reasons (error.errors[0].reason).
_REASON_HINTS = {
    'cannotDownloadFile': 'The file\'s owner has turned off downloading for viewers; ask them to allow it, '
                          'or upload the file by hand.',
    'downloadQuotaExceeded': 'Google has stopped downloads of this file for now because it was downloaded too '
                             'often (it resets within about a day); try later, or upload the file by hand.',
    'insufficientFilePermissions': _SHARING_HINT,
    'forbidden': _SHARING_HINT,
    'appNotAuthorizedToFile': _SHARING_HINT,
    'keyInvalid': _KEY_HINT,
    'ipRefererBlocked': _KEY_HINT,
    'accessNotConfigured': _KEY_HINT,
}
#: Reasons that clear up by themselves: retried instead of failing.
_RATE_LIMIT_REASONS = {'userRateLimitExceeded', 'rateLimitExceeded', 'sharingRateLimitExceeded'}
#: Google's "Sorry..." page, served instead of an API error when it treats a network's traffic as automated.
_AUTOMATED_TRAFFIC_RE = re.compile(r'automated queries|unusual traffic', re.I)
AUTOMATED_TRAFFIC = 'automatedTraffic'


def _google_error(resp):
    """(reason, message) Google gave for a failed request: the Drive API's JSON error, or its
    automated-traffic page. Either part may be '' when Google said nothing more specific."""
    try:
        data = resp.json()
    except ValueError:
        data = None
    error = data.get('error') if isinstance(data, dict) else None
    if isinstance(error, dict):
        first = (error.get('errors') or [{}])[0] or {}
        return first.get('reason') or error.get('status') or '', (error.get('message') or '').strip()
    text = resp.text or ''
    if _AUTOMATED_TRAFFIC_RE.search(text):
        return AUTOMATED_TRAFFIC, ''
    return '', ' '.join(re.sub(r'<[^>]+>', ' ', text).split())[:200]


def _raise_for_drive_status(resp, *, context):
    """Turn a failed Drive response into an error that says what Google actually said, and whether
    trying again can help (RecoverableDriveImportError) or not (PermanentDriveImportError)."""
    code = resp.status_code
    if code == 200:
        return
    reason, message = _google_error(resp)
    said = f' Google said: "{message}"' if message else ''
    if reason == AUTOMATED_TRAFFIC:
        raise RecoverableDriveImportError(
            f'Google is temporarily blocking requests from this network as automated traffic (HTTP {code}, '
            f'while {context}). Wait a few minutes or switch to another network, then import again.',
        )
    if code == 429 or reason in _RATE_LIMIT_REASONS:
        raise RecoverableDriveImportError(
            f'Google Drive is rate-limiting requests (HTTP {code}{f" {reason}" if reason else ""}, '
            f'while {context}).{said}',
        )
    if code >= 500:
        raise RecoverableDriveImportError(f'Google Drive returned {code} while {context}.{said}')
    label = f'HTTP {code}{f" {reason}" if reason else ""}'
    if code == 404:
        raise PermanentDriveImportError(f'Google Drive could not find it ({label}, while {context}).{said} '
                                        'Check the link.')
    hint = _REASON_HINTS.get(reason) or (_SHARING_HINT if code in (401, 403) else '')
    raise PermanentDriveImportError(
        f'Google Drive refused the request ({label}, while {context}).{said}{f" {hint}" if hint else ""}',
    )


def classify_filename(filename):
    """Return the DRIVE_IMPORT_CHECKLIST 'type' slug whose keywords appear
    (case-insensitive substring match) in `filename`, checked in
    DRIVE_IMPORT_CHECKLIST's own order; None if nothing matches. Does not
    know about already-claimed slots -- the caller (run_drive_import_job)
    tracks "first matching, unclaimed slot wins" itself."""
    lower = filename.lower()
    for item in DRIVE_IMPORT_CHECKLIST:
        if any(kw in lower for kw in item['keywords']):
            return item['type']
    return None
