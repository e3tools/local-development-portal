from django.urls import path, include
from rest_framework import routers

from django.shortcuts import redirect
from django.views.generic import RedirectView

from .views import IndexListView, ProfileTemplateView
from .views_partner import (
    PartnerCartView, PartnerOrganizationView, PartnerPositioningsView, PartnerPositioningDetailView,
)
from .views_staff_positionings import StaffPositioningsView, StaffPositioningDetailView
from .ajax_views import FillAdmLevelsSelectFilters, FillSectorsSelectFilters, InvestmentModelViewSet
from .views_category_review import (
    CategoryReviewView, CategoryReviewSectorView, CategoryReviewUndoView,
    CategoryReviewHistoryView, CategoryReviewVerifyView,
)
from .views_new_needs import NewNeedsView, NewNeedAddView, NewNeedAlreadyView, NewNeedUndoView

router = routers.DefaultRouter()
router.register(r'datatable', InvestmentModelViewSet)

app_name = 'investments'
urlpatterns = [
    path('', IndexListView.as_view(), name='home_investments'),
    path('profile', ProfileTemplateView.as_view(), name='profile'),

    # Partner cart and positionings
    path('my-cart/', PartnerCartView.as_view(), name='partner_cart'),
    path('my-organization/', PartnerOrganizationView.as_view(), name='partner_organization'),
    path('my-positionings/', PartnerPositioningsView.as_view(), name='partner_positionings'),
    path('my-positionings/<int:pk>/', PartnerPositioningDetailView.as_view(), name='partner_positioning_detail'),
    # Staff view of the positionings (review for the moderator)
    path('positionings/', StaffPositioningsView.as_view(), name='staff_positionings'),
    path('positionings/<int:pk>/', StaffPositioningDetailView.as_view(), name='staff_positioning_detail'),

    # Former cart / package / notification pages, replaced by the pages above.
    path('cart', RedirectView.as_view(pattern_name='investments:partner_cart'), name='cart'),
    path('package/<int:pk>', RedirectView.as_view(pattern_name='investments:partner_positioning_detail'),
         name='package_detail'),
    path('investor/notifications', RedirectView.as_view(pattern_name='investments:partner_positionings'),
         name='investor_notifications'),
    path('moderator/notifications', RedirectView.as_view(pattern_name='investments:staff_positionings'),
         name='notifications'),
    path('moderator/review/<int:package>',
         lambda request, package: redirect('investments:staff_positioning_detail', pk=package),
         name='package_review'),
    path('ajax/', include([
        path('adm-levels', FillAdmLevelsSelectFilters.as_view()),
        path('sectors', FillSectorsSelectFilters.as_view()),
    ] + router.urls)),

    path('category-review/', include([
        path('', CategoryReviewView.as_view(), name='category_review'),
        path('<int:pk>/sector', CategoryReviewSectorView.as_view(), name='category_review_sector'),
        path('<int:pk>/history', CategoryReviewHistoryView.as_view(), name='category_review_history'),
        path('changes/<int:pk>/undo', CategoryReviewUndoView.as_view(), name='category_review_undo'),
        path('verify', CategoryReviewVerifyView.as_view(), name='category_review_verify'),
    ])),

    path('new-needs/', include([
        path('', NewNeedsView.as_view(), name='new_needs'),
        path('<int:pk>/add', NewNeedAddView.as_view(), name='new_need_add'),
        path('<int:pk>/already', NewNeedAlreadyView.as_view(), name='new_need_already'),
        path('<int:pk>/undo', NewNeedUndoView.as_view(), name='new_need_undo'),
    ])),

    path('export/', include('investments.export.urls')),
]
