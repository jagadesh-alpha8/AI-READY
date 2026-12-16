"""Assigned to you (16 Dec 2026): the facts and gaps (conflicts included) that InGage staff or a coordinator assigned
to an IQAC Coordinator, for that coordinator only.

Why this exists: assigning a fact or a gap saves the assignee (ownership.assign), but the fact, gap and verification
screens and APIs are closed to colleges (Q6, accounts.permissions.close_to_colleges), so the assignee had nowhere to
see the work. These views open only the assigned items, never the sprint's other facts or gaps:

- GET  /assigned-to-me                              items assigned to the user, with counts (?kind, ?type, ?state;
                                                    type=other: the gaps that are not conflicts)
- GET  /assigned-to-me/<fact|gap>/<id>              one assigned item, with its values and sources
- POST /assigned-to-me/gap/<id>/upload-evidence     the existing gap upload (gaps.evidence_upload), where the gap
                                                    type accepts one

Scope: role IQAC Coordinator, assigned_to = the user, and the item's sprint in the user's own institution. Another
coordinator, another college or an unassigned item: 404. Deciding a value (confirm, correct, reject, choose) stays
with InGage (Section A); nothing here changes a fact or closes a gap.
"""
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import NotFound
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import IsIQACCoordinator
from apps.gaps.models import GapEvent, GapItem

from .models import ExtractedFact, FactReviewHistory

#: A fact still waiting for a decision; once confirmed, corrected or rejected its assignment is done.
OPEN_FACT_STATUSES = ('extracted', 'evidence_requested')


def _mine(model, user):
    return model.objects.filter(assigned_to=user, sprint__institution_id=user.institution_id)


def _assigned_event(kind, item):
    """(note, assigned_by name) of the latest assignment to this user."""
    if kind == 'fact':
        e = (FactReviewHistory.objects.filter(fact=item, action=FactReviewHistory.Action.ASSIGNED)
             .select_related('user').order_by('-created_at').first())
        note = e.reason if e else ''
    else:
        e = (GapEvent.objects.filter(gap=item, action=GapEvent.Action.ASSIGNED)
             .select_related('user').order_by('-created_at').first())
        note = e.note if e else ''
    by = (e.user.get_full_name() or e.user.email) if e and e.user else ''
    return note, by


def _document_name(fact):
    doc = fact.source_document or fact.document
    return (doc.original_filename or doc.title or None) if doc else None


def _fact_item(fact, detail=False):
    item = {
        'kind': 'fact', 'id': str(fact.id), 'title': fact.field_name or fact.field_key, 'type': 'fact',
        'type_label': 'Fact to check', 'status': fact.status, 'status_label': fact.get_status_display(),
        'open': fact.status in OPEN_FACT_STATUSES, 'priority': '', 'area': fact.get_pillar_display() if fact.pillar else '',
        'due_date': fact.due_date, 'assigned_at': fact.assigned_at, 'sprint_id': str(fact.sprint_id),
        'can_upload_evidence': False,
    }
    if detail:
        note, by = _assigned_event('fact', fact)
        item.update({'note': note, 'assigned_by': by, 'description': '', 'values': [{
            'side': '', 'value': fact.value, 'document_name': _document_name(fact), 'page': fact.source_page or None,
            'snippet': fact.source_snippet or None}]})
    return item


def _gap_item(gap, detail=False):
    from apps.gaps.evidence_upload import ELIGIBLE_TYPES
    active = gap.status in GapItem.ACTIVE_STATUSES
    item = {
        'kind': 'gap', 'id': str(gap.id), 'title': gap.title, 'type': gap.gap_type,
        'type_label': 'Conflict' if gap.gap_type == GapItem.GapType.CONFLICT else gap.get_gap_type_display(),
        'status': gap.status, 'status_label': gap.get_status_display(), 'open': active,
        'priority': gap.priority, 'area': gap.get_pillar_display() if gap.pillar else '',
        'due_date': gap.due_date, 'assigned_at': gap.assigned_at, 'sprint_id': str(gap.sprint_id),
        'can_upload_evidence': active and gap.gap_type in ELIGIBLE_TYPES,
    }
    if detail:
        from apps.gaps.serializers import _conflict_side
        note, by = _assigned_event('gap', gap)
        if gap.gap_type == GapItem.GapType.CONFLICT:
            from apps.gaps.services import conflict_facts
            facts = [f for f in conflict_facts(gap) if f.sprint_id == gap.sprint_id]
            sides = [_conflict_side(chr(ord('A') + i), f, None) for i, f in enumerate(facts)]
        elif gap.source_fact_id:
            sides = [_conflict_side('', gap.source_fact, None)]
        else:
            sides = []
        item.update({'note': note, 'assigned_by': by, 'description': gap.description, 'values': [{
            'side': s['side'], 'value': s['current_value'], 'document_name': s['document_name'], 'page': s['page'],
            'snippet': s['snippet']} for s in sides]})
    return item


class AssignedToMeListView(APIView):
    permission_classes = [IsIQACCoordinator]

    def get(self, request):
        p = request.query_params
        kind, gtype, state = p.get('kind', ''), p.get('type', ''), p.get('state', '')
        facts = _mine(ExtractedFact, request.user).select_related('source_document', 'document')
        gaps = _mine(GapItem, request.user)
        all_items = [_fact_item(f) for f in facts] + [_gap_item(g) for g in gaps]
        counts = {
            'total': len(all_items),
            'open': sum(1 for i in all_items if i['open']),
            'open_conflicts': sum(1 for i in all_items if i['open'] and i['type'] == GapItem.GapType.CONFLICT),
            'open_facts': sum(1 for i in all_items if i['open'] and i['kind'] == 'fact'),
            # Missing documents and every other gap that is not a conflict.
            'open_other': sum(1 for i in all_items if i['open'] and i['kind'] == 'gap' and i['type'] != GapItem.GapType.CONFLICT),
        }
        items = [i for i in all_items
                 if (not kind or i['kind'] == kind)
                 and (not gtype or (i['type'] != GapItem.GapType.CONFLICT if gtype == 'other' else i['type'] == gtype))
                 and (state != 'open' or i['open']) and (state != 'done' or not i['open'])]
        # Open first, then the nearest due date, then the newest assignment.
        items.sort(key=lambda i: (not i['open'], str(i['due_date'] or '9999'), str(i['assigned_at'] or '')))
        return Response({'counts': counts, 'results': items})


def _get(request, kind, pk):
    if kind == 'fact':
        return get_object_or_404(_mine(ExtractedFact, request.user).select_related('source_document', 'document'), pk=pk)
    if kind == 'gap':
        return get_object_or_404(_mine(GapItem, request.user).select_related('source_fact', 'conflict_fact_b'), pk=pk)
    raise NotFound()


class AssignedToMeDetailView(APIView):
    permission_classes = [IsIQACCoordinator]

    def get(self, request, kind, pk):
        item = _get(request, kind, pk)
        return Response(_fact_item(item, detail=True) if kind == 'fact' else _gap_item(item, detail=True))


class AssignedGapUploadView(APIView):
    """The existing gap upload (gaps/evidence_upload.upload_for_gap) for a gap assigned to the user: it stores the
    file in the gap's sprint, links it to the gap and queues its processing; it never resolves the gap."""
    permission_classes = [IsIQACCoordinator]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request, pk):
        from apps.gaps.evidence_upload import EvidenceUploadError, upload_for_gap
        gap = _get(request, 'gap', pk)
        if not _gap_item(gap)['can_upload_evidence']:
            return Response({'detail': 'This item takes no upload here. Send the document under Documents; '
                                       'InGage links it to this item.'}, status=400)
        try:
            document, reused = upload_for_gap(gap, request.user, request.data.get('file'),
                                              document_type=(request.data.get('document_type') or '').strip())
        except EvidenceUploadError as exc:
            return Response({'detail': str(exc)}, status=400)
        gap.refresh_from_db()
        return Response({'item': _gap_item(gap, detail=True), 'document_id': str(document.id), 'reused': reused},
                        status=201)
