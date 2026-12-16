from django.urls import path

from .evidence_views import (
    AssignedEvidenceRequestDetailView,
    AssignedEvidenceRequestListView,
    AssignedEvidenceSubmitView,
    EvidenceAssessmentRetryView,
    EvidenceNotificationListView,
    EvidenceNotificationReadView,
    EvidenceRequestAssignView,
    EvidenceRequestCommentView,
    EvidenceRequestDetailView,
    EvidenceRequestListView,
    EvidenceRequestReviewView,
    EvidenceRequestSubmitView,
    EvidenceRequestSummaryView,
)

urlpatterns = [
    path('', EvidenceRequestListView.as_view(), name='evidence-requests'),
    path('/summary', EvidenceRequestSummaryView.as_view(), name='evidence-request-summary'),
    # The IQAC Coordinator's own assigned requests and their notices (Section B).
    path('/assigned', AssignedEvidenceRequestListView.as_view(), name='evidence-requests-assigned'),
    path('/assigned/<uuid:pk>', AssignedEvidenceRequestDetailView.as_view(), name='evidence-request-assigned'),
    path('/assigned/<uuid:pk>/submit', AssignedEvidenceSubmitView.as_view(), name='evidence-request-assigned-submit'),
    path('/notifications', EvidenceNotificationListView.as_view(), name='evidence-notifications'),
    path('/notifications/<uuid:pk>/read', EvidenceNotificationReadView.as_view(), name='evidence-notification-read'),
    path('/<uuid:pk>', EvidenceRequestDetailView.as_view(), name='evidence-request-detail'),
    path('/<uuid:pk>/assign', EvidenceRequestAssignView.as_view(), name='evidence-request-assign'),
    path('/<uuid:pk>/comment', EvidenceRequestCommentView.as_view(), name='evidence-request-comment'),
    path('/<uuid:pk>/submit', EvidenceRequestSubmitView.as_view(), name='evidence-request-submit'),
    path('/<uuid:pk>/review', EvidenceRequestReviewView.as_view(), name='evidence-request-review'),
    path('/<uuid:pk>/evidence/<uuid:evidence_id>/retry-assessment', EvidenceAssessmentRetryView.as_view(),
         name='evidence-assessment-retry'),
]
