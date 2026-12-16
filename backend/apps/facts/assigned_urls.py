from django.urls import path

from .assigned_work import AssignedGapUploadView, AssignedToMeDetailView, AssignedToMeListView

# /api/v1/assigned-to-me: facts and gaps assigned to the signed-in IQAC Coordinator (assigned_work.py).
urlpatterns = [
    path('', AssignedToMeListView.as_view(), name='assigned-to-me'),
    path('/gap/<uuid:pk>/upload-evidence', AssignedGapUploadView.as_view(), name='assigned-to-me-gap-upload'),
    path('/<str:kind>/<uuid:pk>', AssignedToMeDetailView.as_view(), name='assigned-to-me-detail'),
]
