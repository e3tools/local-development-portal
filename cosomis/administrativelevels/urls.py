from django.conf.urls import include
from django.urls import path
from django.views.generic import RedirectView

from administrativelevels import views

app_name = 'administrativelevels'

urlpatterns = [
    path('', views.AdministrativeLevelsListView.as_view(), name='list'),  # Administrative levels list path
    path('<int:pk>/', views.AdministrativeLevelDetailView.as_view(), name='detail'),  # The path of the detail
    path('<int:pk>/priorities/', views.LocalityPrioritiesView.as_view(), name='locality_priorities'),
    path('<int:pk>/priorities/export/', views.LocalityPrioritiesExportView.as_view(), name='locality_priorities_export'),
    path('search/', views.AdministrativeLevelSearchListView.as_view(), name='search'),
    # Administrative levels path to search
    path('detail/<int:adm_id>/attachments/download-zip/', views.attachment_download_zip,
         name='attachment_download_zip'),
    # `name` only gives the type of the file to the templates
    path('attachments/<int:pk>/file/<str:name>', views.attachment_file, name='attachment_file'),
    path('attachments/<int:pk>/download/', views.attachment_download_by_id,
         name='attachment_download_by_id'),

    path('village/<int:pk>/', views.AdministrativeLevelDetailView.as_view(), name='village_detail'),
    path('arrondissement/<int:pk>/', views.CantonDetailView.as_view(), name='canton_detail'),
    path('arrondissement/<int:pk>/planning-summary/', views.CantonPlanningSummaryView.as_view(), name='canton_planning_summary'),
    path('arrondissement/<int:pk>/map/', views.CantonMapView.as_view(), name='canton_map'),
    path('commune/<int:pk>/', views.CommuneDetailView.as_view(), name='commune_detail'),
    # Old `canton/` URLs (Togo vocabulary) redirect to their `arrondissement/`
    # equivalent, so bookmarks and shared links keep working.
    path('canton/<int:pk>/', RedirectView.as_view(pattern_name='administrativelevels:canton_detail', permanent=True, query_string=True)),
    path('canton/<int:pk>/planning-summary/', RedirectView.as_view(pattern_name='administrativelevels:canton_planning_summary', permanent=True, query_string=True)),
    path('canton/<int:pk>/map/', RedirectView.as_view(pattern_name='administrativelevels:canton_map', permanent=True, query_string=True)),
    path('region/<int:pk>/', views.AdministrativeLevelDetailView.as_view(), name='region_detail'),
    path('prefecture/<int:pk>/', views.AdministrativeLevelDetailView.as_view(), name='prefecture_detail'),

    path('<int:pk>/infrastructure/<slug:infrastructure>/',
         views.AdministrativeLevelInfrastructureDistributionDetailView.as_view(), name='infrastructure'),

    # The path of the detail of village
    path('attachments/', views.AttachmentListView.as_view(), name='attachments'),  # The path of the attachments list

    path('projects/', views.ProjectListView.as_view(), name='projects'),
    path('projects/<int:pk>/', views.ProjectDetailView.as_view(), name='project-detail'),
    path('projects/<int:pk>/upload-investments/', views.BulkUploadInvestmentsView.as_view(),
         name='project-upload-investments'),
    path('projects/download-manual/', views.DownloadManualView.as_view(), name='download-manual'),
    path('projects/create/', views.ProjectCreateView.as_view(), name='project-create'),

    path('utils/', include('administrativelevels.utils.urls')),
]
