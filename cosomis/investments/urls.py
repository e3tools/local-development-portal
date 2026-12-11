from django.urls import path, include
from rest_framework import routers

from .views import (
    IndexListView, CartView,
    ProfileTemplateView, ModeratorApprovalsListView,
    ModeratorPackageReviewView, PackageDetailView, InvestorApprovesListView,
    InvestorPackageReviewView,
)
from .views_anomalies import AnomaliesReportView, AnomalyObjectDeleteView, AnomalyObjectEditView, MisWorksTypeRegisterView
from .ajax_views import (
    FillAdmLevelsSelectFilters, FillSectorsSelectFilters, InvestmentModelViewSet,
    SubtreeInvestmentsViewSet,
)

router = routers.DefaultRouter()
router.register(r'datatable', InvestmentModelViewSet)
router.register(r'priorities-datatable', SubtreeInvestmentsViewSet, basename='priorities-datatable')

app_name = 'investments'
urlpatterns = [
    path('', IndexListView.as_view(), name='home_investments'),
    path('cart', CartView.as_view(), name='cart'),
    path('profile', ProfileTemplateView.as_view(), name='profile'),
    path('package/<int:pk>', PackageDetailView.as_view(), name='package_detail'),
    path('anomalies', AnomaliesReportView.as_view(), name='anomalies'),
    path('anomalies/delete/<str:model>/<int:pk>/', AnomalyObjectDeleteView.as_view(), name='anomaly_delete'),
    path('anomalies/edit/<str:model>/<int:pk>/', AnomalyObjectEditView.as_view(), name='anomaly_edit'),
    path('anomalies/mis-works-types/register/', MisWorksTypeRegisterView.as_view(), name='anomaly_mis_works_type_register'),
    path('anomalies/<str:tab_key>', AnomaliesReportView.as_view(), name='anomalies_tab'),
    path('moderator/', include([
        path('notifications', ModeratorApprovalsListView.as_view(), name='notifications'),
        path('review/<int:package>', ModeratorPackageReviewView.as_view(), name='package_review'),
    ])),
    path('investor/', include([
        path('notifications', InvestorApprovesListView.as_view(), name='investor_notifications'),
        path('review/<int:package>', InvestorPackageReviewView.as_view(), name='investor_package_review'),
    ])),
    path('ajax/', include([
        path('adm-levels', FillAdmLevelsSelectFilters.as_view()),
        path('sectors', FillSectorsSelectFilters.as_view()),
    ] + router.urls)),

    path('export/', include('investments.export.urls')),
]
