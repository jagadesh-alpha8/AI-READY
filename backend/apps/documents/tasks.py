import logging
from time import sleep

from celery import shared_task
from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from .constants import DRIVE_IMPORT_CHECKLIST, UNCLASSIFIED_DOCUMENT_TYPE
from .drive_import import (
    classify_filename, download_drive_file, is_importable, list_drive_folder_files, parse_drive_folder_id,
)
from .exceptions import PermanentDriveImportError, RecoverableDriveImportError
from .services import DocumentValidationError, create_document_from_file

logger = logging.getLogger(__name__)


@shared_task(bind=True, max_retries=settings.GOOGLE_DRIVE_IMPORT_MAX_RETRIES, acks_late=True)
def run_drive_import_job(self, job_id):
    """Scan a Drive folder (root + every subfolder) and import EVERY supported
    file through the same document-creation path as a manual upload.

    A filename's checklist keywords are only a hint: a matching file is
    imported with that type (document_type_source=filename), any other file
    as 'unclassified' (document_type_source=none). The real category comes
    from the AI reading the content during extraction (Document.ai_*). The
    first match per slot is still reported in `results` as the scan summary.
    A single file's failure (bad export, validation reject, unsupported type)
    doesn't fail the whole job -- it's recorded in `results['skipped_files']`
    and the rest keep going.
    """
    from .models import Document, DriveImportJob

    try:
        job = DriveImportJob.objects.select_related('sprint').get(id=job_id)
    except DriveImportJob.DoesNotExist:
        logger.error('documents.drive_import.missing_job job_id=%s', job_id)
        return None

    from .drive_oauth import DriveBearer, RECONNECT
    if job.celery_task_id and self.request.id and job.celery_task_id != self.request.id:
        return None
    from .drive_service_account import service_account_credential
    try:
        # A connected user's account, else InGage's service account (key, or the VM's own account), else the anonymous API key (which Google cuts
        # off as automated traffic after roughly 150-200 downloads).
        credential = DriveBearer(job) if job.connection_id else (
            service_account_credential() or settings.GOOGLE_DRIVE_API_KEY)
    except PermanentDriveImportError as exc:
        _fail(job, str(exc))
        return None
    if not credential:
        _fail(
            job,
            'Google Drive is not configured on the server (set GOOGLE_DRIVE_USE_VM_CREDENTIALS, '
            'GOOGLE_DRIVE_SERVICE_ACCOUNT_JSON or '
            'GOOGLE_DRIVE_API_KEY). Contact your administrator.',
        )
        return None

    if not _set_status(
        job, DriveImportJob.Status.SCANNING, started_at=job.started_at or timezone.now(), error_message='',
    ):
        logger.info('documents.drive_import.cancelled_before_start job_id=%s', job.id)
        return None
    logger.info('documents.drive_import.scanning job_id=%s attempt=%d', job.id, self.request.retries + 1)

    try:
        folder_id = parse_drive_folder_id(job.drive_url)
        # Walk the WHOLE tree -- root folder plus every subfolder. Every file
        # is imported, not just one per checklist slot, so there is no early
        # stop once the checklist fills up.
        files = list_drive_folder_files(
            folder_id, credential, settings.GOOGLE_DRIVE_IMPORT_MAX_FILES,
            max_folders=settings.GOOGLE_DRIVE_IMPORT_MAX_FOLDERS,
            # OAuth checks the account binding in the worker's DB connection.
            max_workers=1 if job.connection_id else max(1, min(2, settings.GOOGLE_DRIVE_IMPORT_CONCURRENCY)),
            require_complete=True,
        )
    except PermanentDriveImportError as exc:
        _fail(job, str(exc))
        return None
    except RecoverableDriveImportError as exc:
        return _handle_recoverable(self, job, exc)

    if not files:
        _fail(
            job,
            'No files were found in this Drive folder. Check the link, and make sure the '
            'folder is shared as "Anyone with the link — Viewer".',
        )
        return None

    job.files_scanned = len(files)
    job.save(update_fields=['files_scanned', 'updated_at'])

    skipped = []
    importable = []
    for entry in files:
        if is_importable(entry):
            importable.append(entry)
        else:
            skipped.append({**_source_identity(entry), 'filename': _display_name(entry),
                            'reason': 'Unsupported file type.', 'reason_code': 'unsupported_type'})

    claimed = _claim_slots(importable)
    slot_by_file_id = {meta['id']: slot for slot, meta in claimed.items()}

    if not _set_status(job, DriveImportJob.Status.DOWNLOADING):
        logger.info('documents.drive_import.cancelled_after_scan job_id=%s', job.id)
        return str(job.id)

    checklist_by_slot = {item['type']: item for item in DRIVE_IMPORT_CHECKLIST}
    results = {
        item['type']: {'status': 'missing', 'filename': None, 'document_id': None}
        for item in DRIVE_IMPORT_CHECKLIST
    }
    additional = []
    imported = 0
    progress = {'processed': 0, 'total': len(importable), 'current_file': ''}
    results.update(additional_files=additional, skipped_files=skipped, progress=progress)

    # A retry rescans the folder. Keep successful records and final validation
    # decisions, but put transient download failures back into the queue.
    if (job.results or {}).get('progress'):
        results = job.results
        additional = results['additional_files']
        imported = job.files_imported
        done = {row['drive_file_id'] for row in additional}
        done.update(row['drive_file_id'] for row in results.values()
                    if isinstance(row, dict) and row.get('document_id'))
        for row in results['skipped_files']:
            if row.get('reason_code') in ('validation_rejected', 'permanent_download_failure'):
                skipped.append(row)
                done.add(row['drive_file_id'])
        results.update(skipped_files=skipped, progress=progress)
        progress['processed'] = sum(entry['id'] in done for entry in importable)
        importable = [entry for entry in importable if entry['id'] not in done]
        slot_by_file_id = {key: slot for key, slot in slot_by_file_id.items()
                           if not results.get(slot, {}).get('document_id')}
        DriveImportJob.objects.filter(pk=job.pk, celery_task_id=job.celery_task_id).update(
            results=results, updated_at=timezone.now())

    cancelled = False
    for entry, outcome in _iter_downloads(importable, credential):
        # Checked before every file: a Stop click lands between two files,
        # keeping everything imported so far and importing nothing more.
        if _is_cancelled(job):
            cancelled = True
            break
        progress['current_file'] = _display_name(entry)
        if isinstance(outcome, RecoverableDriveImportError):
            return _handle_recoverable(self, job, outcome)
        if isinstance(outcome, PermanentDriveImportError) and str(outcome) == RECONNECT:
            _fail(job, RECONNECT)
            return None
        if isinstance(outcome, Exception):
            skipped.append({**_source_identity(entry), 'filename': _display_name(entry),
                            'reason': str(outcome), 'reason_code': 'permanent_download_failure'})
            _save_progress(job, results, imported, progress)
            continue
        content, filename, mime_type = outcome

        slot = slot_by_file_id.get(entry['id'])
        hint = classify_filename(entry['name'])
        if hint:
            # A filename hint, not a verdict -- the AI confirms or overrides
            # it from the content during extraction.
            document_type, owner_role = hint, checklist_by_slot[hint]['owner']
            type_source = Document.TypeSource.FILENAME
        else:
            document_type, owner_role = UNCLASSIFIED_DOCUMENT_TYPE, ''
            type_source = Document.TypeSource.NONE

        upload = SimpleUploadedFile(filename, content, content_type=mime_type)
        try:
            document = create_document_from_file(
                sprint=job.sprint, file_obj=upload, document_type=document_type,
                owner_role=owner_role, uploaded_by=job.created_by, document_type_source=type_source,
                drive_file_id=entry['id'], source_path=_display_name(entry, filename),
            )
        except DocumentValidationError as exc:
            skipped.append({**_source_identity(entry, filename), 'filename': _display_name(entry, filename),
                            'reason': _flatten_errors(exc.errors), 'reason_code': 'validation_rejected'})
            _save_progress(job, results, imported, progress)
            continue

        imported += 1
        if slot:
            results[slot] = {**_source_identity(entry, filename), 'status': 'found',
                             'filename': filename, 'document_id': str(document.id)}
        else:
            additional.append({
                **_source_identity(entry, filename),
                'filename': filename, 'folder': entry.get('folder_path', ''), 'document_id': str(document.id),
            })
        _save_progress(job, results, imported, progress)

    progress['current_file'] = ''
    job.results = results
    job.files_imported = imported
    type(job).objects.filter(pk=job.pk, celery_task_id=job.celery_task_id).update(
        results=results, files_imported=imported, updated_at=timezone.now())
    if cancelled or not _set_status(job, DriveImportJob.Status.COMPLETED, completed_at=timezone.now()):
        logger.info('documents.drive_import.cancelled job_id=%s imported=%d', job.id, imported)
    else:
        logger.info('documents.drive_import.completed job_id=%s imported=%d', job.id, imported)
    return str(job.id)


def _set_status(job, status, **fields):
    """Move the job to `status` unless the user already cancelled it.

    A conditional UPDATE rather than `job.save()`, so a Stop click that lands
    while this worker is mid-step can never be overwritten back to an active
    or completed status. Returns False if the job was cancelled.
    """
    from .models import DriveImportJob

    updated = DriveImportJob.objects.filter(id=job.id, celery_task_id=job.celery_task_id).exclude(
        status=DriveImportJob.Status.CANCELLED,
    ).update(status=status, updated_at=timezone.now(), **fields)
    if not updated:
        job.status = DriveImportJob.Status.CANCELLED
        return False
    job.status = status
    for name, value in fields.items():
        setattr(job, name, value)
    return True


def _is_cancelled(job):
    from .models import DriveImportJob

    return not DriveImportJob.objects.filter(
        id=job.id, celery_task_id=job.celery_task_id, status=DriveImportJob.Status.DOWNLOADING,
    ).exists()


def _claim_slots(files):
    """Map each checklist slot to the FIRST file whose name matches it.

    First-match-wins in listing order, which is why the folder walk keeps its
    ordering deterministic even when it fetches folders concurrently.
    """
    claimed = {}
    for entry in files:
        slot = classify_filename(entry['name'])
        if slot is None or slot in claimed:
            continue
        claimed[slot] = entry
    return claimed


def _display_name(entry, filename=None):
    """'Reports/2024/AQAR.pdf' for a subfolder file, the plain name for root."""
    name = filename or entry['name']
    folder = entry.get('folder_path', '')
    return f'{folder}/{name}' if folder else name


def _source_identity(entry, filename=None):
    return {'drive_file_id': entry['id'], 'source_path': _display_name(entry, filename)}


def _flatten_errors(errors):
    """DRF serializer errors -> one readable line for the results panel."""
    if isinstance(errors, dict):
        return ' '.join(_flatten_errors(v) for v in errors.values())
    if isinstance(errors, (list, tuple)):
        return ' '.join(_flatten_errors(v) for v in errors)
    return str(errors)


def _save_progress(job, results, imported, progress):
    """Persist per-file progress so the polling page can update mid-import."""
    progress['processed'] += 1
    job.results = results
    job.files_imported = imported
    type(job).objects.filter(pk=job.pk, celery_task_id=job.celery_task_id).update(
        results=results, files_imported=imported, updated_at=timezone.now())


def _iter_downloads(entries, credential):
    """Pace large imports and stop issuing requests on a temporary block."""
    for index, entry in enumerate(entries):
        if index:
            sleep(2)
        try:
            outcome = download_drive_file(entry, credential)
        except (PermanentDriveImportError, RecoverableDriveImportError) as exc:
            outcome = exc
        yield entry, outcome


def _handle_recoverable(task, job, exc):
    from .models import DriveImportJob

    blocked = 'automated traffic' in str(exc) or 'rate-limiting' in str(exc)
    max_retries = 48 if blocked else settings.GOOGLE_DRIVE_IMPORT_MAX_RETRIES
    attempt = task.request.retries + 1

    if attempt > max_retries:
        logger.error('documents.drive_import.retries_exhausted job_id=%s attempts=%d', job.id, attempt)
        _fail(job, f'Failed after {max_retries} retries: {exc}')
        return None

    delay = settings.GOOGLE_DRIVE_IMPORT_RETRY_BACKOFF_SECONDS
    if blocked:
        delay = max(delay, 300)
    countdown = min(1800, delay * (2 ** min(task.request.retries, 8)))
    message = f'{str(exc).split(" Wait a few minutes")[0]} Automatic retry in {countdown} seconds.'
    if not _set_status(job, DriveImportJob.Status.SCANNING, error_message=message):
        return None
    logger.warning('documents.drive_import.retrying job_id=%s attempt=%d delay=%d',
                   job.id, attempt, countdown)
    raise task.retry(exc=exc, countdown=countdown, max_retries=max_retries)


def _fail(job, message):
    from .models import DriveImportJob

    _set_status(job, DriveImportJob.Status.FAILED, error_message=message, completed_at=timezone.now())
