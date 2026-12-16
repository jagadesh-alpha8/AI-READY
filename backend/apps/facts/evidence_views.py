from datetime import date

from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import generics
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import (
    CanContribute,
    CanReviewFacts,
    get_accessible_institution_ids,
    require_institution_access,
)
from apps.sprints.access import get_authorized_sprint
from config.pagination import OptionalPageNumberPagination

from . import evidence_requests as svc
from .evidence_serializers import (
    AssigneeSerializer,
    EvidenceAssignSerializer,
    EvidenceCommentSerializer,
    EvidenceRequestDetailSerializer,
    EvidenceRequestSerializer,
    EvidenceReviewSerializer,
    EvidenceSubmitSerializer,
)
from .models import EvidenceRequest


def _scoped(user):
    qs = EvidenceRequest.objects.select_related(
        'fact', 'sprint__institution', 'requested_by', 'assigned_to', 'resolved_by').prefetch_related('evidence')
    allowed = get_accessible_institution_ids(user)
    return qs if allowed is None else qs.filter(sprint__institution_id__in=allowed)


def _filter(qs, params, user):
    """?status=open,returned  ?unresolved=true  ?overdue=true  ?assigned_to=me|<uuid>  ?sprint=<uuid>"""
    if params.get('status'):
        qs = qs.filter(status__in=[s for s in params['status'].split(',') if s])
    if params.get('unresolved') == 'true':
        qs = qs.filter(status__in=EvidenceRequest.UNRESOLVED)
    if params.get('overdue') == 'true':
        qs = qs.filter(status__in=EvidenceRequest.UNRESOLVED, due_date__lt=date.today())
    assigned = params.get('assigned_to')
    if assigned == 'me':
        qs = qs.filter(assigned_to=user)
    elif assigned == 'none':
        qs = qs.filter(assigned_to__isnull=True)
    elif assigned:
        qs = qs.filter(assigned_to_id=assigned)
    sprint = _requested_sprint(params, user)
    if sprint is not None:
        qs = qs.filter(sprint=sprint)
    return qs


def _requested_sprint(params, user):
    """?sprint=<uuid> -> that sprint, after checking the user may open it (404 / 403 otherwise, never an empty
    list that hides a wrong id). Missing or "all" -> None: every sprint the user's institution scope allows."""
    import uuid

    from rest_framework.exceptions import NotFound

    value = (params.get('sprint') or '').strip()
    if not value or value == 'all':
        return None
    try:
        uuid.UUID(value)
    except ValueError:
        raise NotFound('Unknown sprint.')
    return get_authorized_sprint(user, value)


def _get(user, pk):
    request = get_object_or_404(_scoped(user), pk=pk)
    require_institution_access(user, request)
    return request


def _detail(request_obj):
    fresh = (EvidenceRequest.objects.select_related('fact', 'sprint__institution', 'requested_by', 'assigned_to',
                                                    'resolved_by')
             .prefetch_related('evidence__document', 'evidence__submitted_by', 'evidence__reviewed_by',
                               'events__user').get(pk=request_obj.pk))
    return Response(EvidenceRequestDetailSerializer(fresh).data)


def _run(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except svc.EvidenceRequestError as exc:
        raise ValidationError({'detail': str(exc)})


class EvidenceRequestListView(generics.ListAPIView):
    """Every evidence request the user can see (their college's, or all for InGage staff). The in-app task
    list: `?assigned_to=me&unresolved=true` is what is waiting on the current user."""
    serializer_class = EvidenceRequestSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = OptionalPageNumberPagination

    def get_queryset(self):
        return _filter(_scoped(self.request.user), self.request.query_params, self.request.user)


class SprintEvidenceRequestListView(EvidenceRequestListView):
    def get_queryset(self):
        get_authorized_sprint(self.request.user, self.kwargs['sprint_id'])
        return super().get_queryset().filter(sprint_id=self.kwargs['sprint_id'])


class EvidenceRequestSummaryView(APIView):
    """Counts for the sidebar badge: unresolved requests assigned to me (and how many are overdue)."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        scoped = _scoped(request.user)
        sprint = _requested_sprint(request.query_params, request.user)  # ?sprint=<uuid>: that sprint only
        if sprint is not None:
            scoped = scoped.filter(sprint=sprint)
        mine = scoped.filter(assigned_to=request.user, status__in=EvidenceRequest.UNRESOLVED)
        return Response({
            'assigned_to_me': mine.exclude(status__in=[EvidenceRequest.Status.SUBMITTED,
                                                       EvidenceRequest.Status.PROCESSING,
                                                       EvidenceRequest.Status.READY_FOR_REVIEW]).count(),
            'assigned_to_me_overdue': mine.filter(due_date__lt=date.today()).count(),
            'awaiting_my_review': scoped.filter(
                requested_by=request.user,
                status__in=[EvidenceRequest.Status.SUBMITTED, EvidenceRequest.Status.READY_FOR_REVIEW]).count(),
        })


class SprintEvidenceAssigneesView(APIView):
    """Who a request in this sprint can be assigned to: active, non-viewer users of the college."""
    permission_classes = [IsAuthenticated]

    def get(self, request, sprint_id):
        sprint = get_authorized_sprint(request.user, sprint_id)
        return Response(AssigneeSerializer(svc.eligible_assignees(sprint), many=True).data)


class EvidenceRequestDetailView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses=EvidenceRequestDetailSerializer)
    def get(self, request, pk):
        return _detail(_get(request.user, pk))


class EvidenceRequestAssignView(APIView):
    permission_classes = [CanContribute]

    @extend_schema(request=EvidenceAssignSerializer, responses=EvidenceRequestDetailSerializer)
    def post(self, request, pk):
        obj = _get(request.user, pk)
        body = EvidenceAssignSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        _run(svc.assign, obj, request.user, body.validated_data['assigned_to'], body.validated_data['note'])
        return _detail(obj)


class EvidenceRequestCommentView(APIView):
    permission_classes = [CanContribute]

    @extend_schema(request=EvidenceCommentSerializer, responses=EvidenceRequestDetailSerializer)
    def post(self, request, pk):
        obj = _get(request.user, pk)
        body = EvidenceCommentSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        _run(svc.comment, obj, request.user, body.validated_data['note'])
        return _detail(obj)


class EvidenceRequestSubmitView(APIView):
    """The assigned person uploads a file (multipart `file`) or names an existing sprint document."""
    permission_classes = [CanContribute]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    @extend_schema(request=EvidenceSubmitSerializer, responses=EvidenceRequestDetailSerializer)
    def post(self, request, pk):
        obj = _get(request.user, pk)
        body = EvidenceSubmitSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        d = body.validated_data
        _run(svc.submit_evidence, obj, request.user, document_id=d.get('document_id'), file=d.get('file'),
             submitted_text=d.get('submitted_text', ''), source_context=d.get('source_context', ''),
             document_type=d['document_type'], source_page=d['source_page'], source_snippet=d['source_snippet'],
             note=d['note'], run_extraction=d['run_extraction'])
        return _detail(obj)


class EvidenceRequestReviewView(APIView):
    """A reviewer's decision: accept | accept_corrected | reject | withdraw."""
    permission_classes = [CanReviewFacts]

    @extend_schema(request=EvidenceReviewSerializer, responses=EvidenceRequestDetailSerializer)
    def post(self, request, pk):
        obj = _get(request.user, pk)
        body = EvidenceReviewSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        d = body.validated_data
        _run(svc.review, obj, request.user, d['decision'], evidence_id=d.get('evidence_id'), reason=d['reason'],
             corrected_value=d.get('corrected_value'), has_corrected_value='corrected_value' in request.data,
             source_page=d.get('source_page'), source_snippet=d.get('source_snippet'),
             return_to_assignee=d['return_to_assignee'])
        return _detail(obj)


class EvidenceAssessmentRetryView(APIView):
    """POST /evidence-requests/<id>/evidence/<evidence_id>/retry-assessment -- a reviewer retries a failed AI
    assessment of that submission (no re-upload, no extraction). 409 while one is already queued or running."""
    permission_classes = [CanReviewFacts]

    @extend_schema(request=None, responses=EvidenceRequestDetailSerializer)
    def post(self, request, pk, evidence_id):
        obj = _get(request.user, pk)
        try:
            svc.request_assessment_retry(obj, request.user, evidence_id)
        except svc.RetryInProgress as exc:  # nothing new started; the current state comes back
            return Response({**_detail(obj).data, 'detail': str(exc), 'code': 'retry_in_progress'}, status=409)
        except svc.EvidenceRequestError as exc:
            raise ValidationError({'detail': str(exc)})
        return _detail(obj)


# Q6 (walkthrough decision, 4 Dec 2026): InGage staff only until these screens are rebuilt for colleges.
from apps.accounts.permissions import close_to_colleges  # noqa: E402

close_to_colleges(EvidenceRequestListView, SprintEvidenceRequestListView, EvidenceRequestSummaryView, SprintEvidenceAssigneesView, EvidenceRequestDetailView, EvidenceRequestAssignView, EvidenceRequestCommentView, EvidenceRequestSubmitView, EvidenceRequestReviewView, EvidenceAssessmentRetryView)


# -- The assignee's own view (flow audit, Section B, 16 Dec 2026) ----------------------------------------------------
# The views above stay closed to colleges (Q6). These open exactly one thing to an IQAC Coordinator: the evidence
# requests assigned to them now, in their own institution. Anything else -- another person's request, an unassigned
# one, one reassigned away, another college's -- is a 404, by list, by link or by id.

from django.utils import timezone  # noqa: E402

from apps.accounts.permissions import IsIQACCoordinator  # noqa: E402

from .evidence_serializers import (  # noqa: E402
    AssignedEvidenceRequestSerializer,
    EvidenceNotificationSerializer,
)
from .models import EvidenceAssignmentNotification  # noqa: E402


def assigned_to(user):
    """The requests `user` may open as their assignee: assigned to them, in their own institution."""
    if user.role != user.Role.IQAC_COORDINATOR or not user.institution_id:
        return EvidenceRequest.objects.none()
    return (EvidenceRequest.objects.filter(assigned_to=user, sprint__institution_id=user.institution_id)
            .select_related('fact', 'sprint', 'requested_by')
            .prefetch_related('evidence__document', 'evidence__submitted_by'))


def _assigned_get(user, pk):
    return get_object_or_404(assigned_to(user), pk=pk)


class AssignedEvidenceRequestListView(generics.ListAPIView):
    """GET /evidence-requests/assigned -- the current user's assigned requests, newest first."""
    serializer_class = AssignedEvidenceRequestSerializer
    permission_classes = [IsIQACCoordinator]
    pagination_class = OptionalPageNumberPagination

    def get_queryset(self):
        qs = assigned_to(self.request.user)
        if self.request.query_params.get('unresolved') == 'true':
            qs = qs.filter(status__in=EvidenceRequest.UNRESOLVED)
        return qs


class AssignedEvidenceRequestDetailView(APIView):
    permission_classes = [IsIQACCoordinator]

    @extend_schema(responses=AssignedEvidenceRequestSerializer)
    def get(self, request, pk):
        return Response(AssignedEvidenceRequestSerializer(_assigned_get(request.user, pk)).data)


class AssignedEvidenceSubmitView(APIView):
    """POST /evidence-requests/assigned/<id>/submit -- the assignee sends a file (multipart `file`), one document of
    the same sprint (`document_id`), or sourced text. Same service, statuses, processing and staff review as before."""
    permission_classes = [IsIQACCoordinator]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    @extend_schema(request=EvidenceSubmitSerializer, responses=AssignedEvidenceRequestSerializer)
    def post(self, request, pk):
        obj = _assigned_get(request.user, pk)
        body = EvidenceSubmitSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        d = body.validated_data
        _run(svc.submit_evidence, obj, request.user, document_id=d.get('document_id'), file=d.get('file'),
             submitted_text=d.get('submitted_text', ''), source_context=d.get('source_context', ''),
             document_type=d['document_type'], source_page=d['source_page'], source_snippet=d['source_snippet'],
             note=d['note'], run_extraction=d['run_extraction'])
        return Response(AssignedEvidenceRequestSerializer(_assigned_get(request.user, pk)).data)


def _my_notifications(user):
    # A notice about a request since reassigned to someone else is no longer theirs to act on.
    return (EvidenceAssignmentNotification.objects
            .filter(recipient=user, request__assigned_to=user, request__sprint__institution_id=user.institution_id)
            .select_related('request__fact'))


class EvidenceNotificationListView(APIView):
    """GET /evidence-requests/notifications -- the current user's assignment notices and how many are unread."""
    permission_classes = [IsIQACCoordinator]

    def get(self, request):
        qs = _my_notifications(request.user)
        return Response({'unread': qs.filter(read_at__isnull=True).count(),
                         'results': EvidenceNotificationSerializer(qs[:50], many=True).data})


class EvidenceNotificationReadView(APIView):
    """POST /evidence-requests/notifications/<id>/read -- mark one notice read (repeating it changes nothing)."""
    permission_classes = [IsIQACCoordinator]

    def post(self, request, pk):
        notice = get_object_or_404(_my_notifications(request.user), pk=pk)
        if notice.read_at is None:
            notice.read_at = timezone.now()
            notice.save(update_fields=['read_at'])
        return Response(EvidenceNotificationSerializer(notice).data)
