"""
Code removed on purpose must not come back with a merge from another branch.

The list lives in docs/code-supprime.md: files and URL names written between
backticks in the first column of the "Fichiers" and "Routes" tables.
"""

import re
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase
from django.urls import NoReverseMatch, reverse

REGISTRY = Path(settings.BASE_DIR) / "docs" / "code-supprime.md"


def registry_entries(section):
    """First-column `values` of the table under the "## <section>" heading."""
    text = REGISTRY.read_text(encoding="utf-8")
    match = re.search(rf"^## {re.escape(section)}\s*$(.*?)(?=^## |\Z)", text, re.M | re.S)
    if not match:
        return []
    return re.findall(r"^\|\s*`([^`]+)`\s*\|", match.group(1), re.M)


class RemovedCodeTest(SimpleTestCase):
    def test_registry_is_readable(self):
        self.assertTrue(REGISTRY.exists(), REGISTRY)
        self.assertTrue(registry_entries("Fichiers"))
        self.assertTrue(registry_entries("Routes (noms d'URL)"))

    def test_removed_files_stay_removed(self):
        back = [path for path in registry_entries("Fichiers") if (Path(settings.BASE_DIR) / path).exists()]
        self.assertEqual(back, [], "Files listed in docs/code-supprime.md are back (merge from another branch?)")

    def test_removed_routes_stay_removed(self):
        back = []
        for name in registry_entries("Routes (noms d'URL)"):
            for args in ((), (1,), (1, 1), (1, "x")):
                try:
                    reverse(name, args=args)
                except NoReverseMatch:
                    continue
                back.append(name)
                break
        self.assertEqual(back, [], "URL names listed in docs/code-supprime.md are back (merge from another branch?)")
