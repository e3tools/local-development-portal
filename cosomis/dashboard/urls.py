from django.urls import path
from django.conf.urls import include
from django.views.generic import RedirectView

from . import views_summary
from investments.ajax_views import FillAdmLevelsSelectFilters, StatisticsView

app_name = 'dashboard'

# The former dashboards (sub-project tracking, administrative levels: Togo
# waves / phases / CVD) were removed; their URLs lead to the current one so
# bookmarks keep working.
_to_summary = RedirectView.as_view(pattern_name='dashboard:dashboard_summary', permanent=True)

urlpatterns = [
    path('', _to_summary),
    path('subprojects/', _to_summary),
    path('administrativelevels/', _to_summary),
    path('dashboard-summary/', views_summary.DashboardSummaryView.as_view(), name='dashboard_summary'),
    path('dashboard-summary/ajax/', include([
            path('adm-levels', FillAdmLevelsSelectFilters.as_view()),
            path('statistics/', StatisticsView.as_view(), name='statistics'),
    ])),
]
