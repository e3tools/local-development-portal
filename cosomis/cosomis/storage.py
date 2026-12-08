"""Stockages des fichiers statiques avec version des fichiers personnalisés.

`{% static 'css/custom.css' %}` donne `/static/css/custom.css?v=<CUSTOM_STATIC_FILES_VERSION>` : changer la
version (réglage ou variable d'environnement) force le navigateur à recharger les CSS, JS et images du projet
au lieu de garder sa copie en cache. Les bibliothèques (AdminLTE, plugins, admin...) ne sont pas concernées.
"""
from urllib.parse import quote

from django.conf import settings
from django.contrib.staticfiles.storage import StaticFilesStorage
from whitenoise.storage import CompressedManifestStaticFilesStorage

# Dossiers de cosomis/static qui contiennent les fichiers propres au projet
CUSTOM_STATIC_PREFIXES = ('css/', 'js/', 'images/')


class CustomStaticVersionMixin:
    def url(self, name, *args, **kwargs):
        url = super().url(name, *args, **kwargs)
        version = getattr(settings, 'CUSTOM_STATIC_FILES_VERSION', '')
        if version and name and name.replace('\\', '/').lstrip('/').startswith(CUSTOM_STATIC_PREFIXES):
            url += ('&' if '?' in url else '?') + 'v=' + quote(str(version))
        return url


class VersionedStaticFilesStorage(CustomStaticVersionMixin, StaticFilesStorage):
    pass


class VersionedCompressedManifestStaticFilesStorage(CustomStaticVersionMixin, CompressedManifestStaticFilesStorage):
    pass
