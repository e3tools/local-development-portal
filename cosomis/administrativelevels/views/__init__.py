"""
Views of the administrativelevels app, split by theme. Every view is
re-exported here so `urls.py` keeps using `views.<Name>`.
"""

from .search import (
    AdministrativeLevelsListView,
    AdministrativeLevelCreateView,
    AdministrativeLevelSearchListView,
)

from .profiles import (
    AdministrativeLevelDetailView,
    AdministrativeLevelInfrastructureDistributionDetailView,
    CommuneDetailView,
    CantonDetailView,
    CantonPlanningSummaryView,
    CantonMapView,
    DownloadManualView,
)

from .priorities import (
    LocalityPrioritiesView,
    LocalityPrioritiesExportView,
)

from .projects import (
    ProjectListView,
    ProjectDetailView,
    ProjectCreateView,
    BulkUploadInvestmentsView,
)

from .attachments import (
    AttachmentListView,
    attachment_download_by_id,
    attachment_download_zip,
)

__all__ = [
    "AdministrativeLevelsListView",
    "AdministrativeLevelCreateView",
    "AdministrativeLevelSearchListView",
    "AdministrativeLevelDetailView",
    "AdministrativeLevelInfrastructureDistributionDetailView",
    "CommuneDetailView",
    "CantonDetailView",
    "CantonPlanningSummaryView",
    "CantonMapView",
    "DownloadManualView",
    "LocalityPrioritiesView",
    "LocalityPrioritiesExportView",
    "ProjectListView",
    "ProjectDetailView",
    "ProjectCreateView",
    "BulkUploadInvestmentsView",
    "AttachmentListView",
    "attachment_download_by_id",
    "attachment_download_zip",
]
