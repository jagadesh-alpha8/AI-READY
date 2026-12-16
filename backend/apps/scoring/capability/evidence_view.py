"""Readable names for the run evidence response (RunEvidenceView, 16 Dec 2026): the cited documents as the run froze
them, and the requirement text from the run's own rubric. Read-only; nothing about the run changes."""


def cited_documents(run, sprint_id, sources):
    """{document_id: {...}} for the documents the cited excerpts come from, in one query.

    The filename is the one frozen in the run's manifest (what the run read). `available` says whether the original is
    still stored in this assessment, and `changed` whether its file differs from the frozen checksum. Documents of
    another assessment are never looked up."""
    from apps.documents.constants import humanize_document_type
    from apps.documents.models import Document
    ids = {s.get('document_id') for s in sources if s.get('document_id')}
    if not ids:
        return {}
    frozen = {str(m.get('document_id')): m for m in (run.inputs.get('manifest') or []) if str(m.get('document_id')) in ids}
    live = {str(d.pk): d for d in Document.objects.filter(pk__in=ids, sprint_id=sprint_id)
            .only('id', 'original_filename', 'title', 'document_type', 'mime_type', 'checksum', 'file')}
    out = {}
    for doc_id in ids:
        m, d = frozen.get(doc_id) or {}, live.get(doc_id)
        out[doc_id] = {
            'filename': m.get('filename') or (d.original_filename if d else '') or '',
            'category': humanize_document_type(d.document_type) if d and d.document_type else '',
            'mime_type': d.mime_type if d else '',
            'available': bool(d and d.file),
            'changed': bool(d and m.get('checksum') and d.checksum and d.checksum != m.get('checksum')),
        }
    return out


def requirement_texts(run, records):
    """{condition_id: {text, level, indicator_code, indicator_name}} from the rubric frozen with the run."""
    wanted = {r['condition_id'] for r in records}
    out = {}
    for indicator in (run.inputs.get('rubric') or {}).get('indicators') or []:
        for c in indicator.get('conditions') or []:
            if c.get('id') in wanted:
                out[c['id']] = {'text': c.get('text') or '', 'level': c.get('level') or '',
                                'indicator_code': indicator.get('code') or '', 'indicator_name': indicator.get('name') or ''}
    return out
