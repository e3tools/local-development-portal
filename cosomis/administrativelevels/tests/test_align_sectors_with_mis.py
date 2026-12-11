"""align_sectors_with_mis : Category renommées/fusionnées sur les secteurs MIS, Investment déplacés sur le Sector de
leur type MIS, types de travaux déduits du titre, nettoyage des Sector vides ; relance sans effet."""
import contextlib
import io

from django.core.management import call_command
from django.test import TestCase

from administrativelevels.mis_subproject_types import TYPE_SECTOR, MIS_SUBPROJECT_TYPES
from administrativelevels.models import Category, Sector
from administrativelevels.tests._mis_fixtures import SyncFixturesMixin
from investments.models import Investment

CMS = 'CMS (Centre Médico-Social)'
FORAGE = 'Forage photovoltaïque en communauté pour l’eau potable'


class AlignSectorsWithMisTests(SyncFixturesMixin, TestCase):
    def align(self, apply=True):
        with contextlib.redirect_stdout(io.StringIO()):
            call_command('align_sectors_with_mis', apply=apply, stdout=io.StringIO())

    def state(self):
        return (
            sorted(Category.objects.values_list('name', flat=True)),
            sorted(Sector.objects.values_list('name', 'category__name')),
            sorted(Investment.objects.values_list('pk', 'sector__name', 'works_type__name')),
        )

    def test_full_alignment(self):
        cms = self.priority('Construction CMS', self.sector('Construction CMS', 'Santé'))
        forage = self.priority('Réalisation Forage photovoltaïque AEP',
                               self.sector('Réalisation Forage photovoltaïque AEP', 'Eau'))
        hangar = self.priority('Hangars', self.sector('Hangars', 'Marché et commerce'))
        teachers = self.priority('Formation des enseignants', self.sector('Formation des enseignants', 'Education'))
        self.sector('Libellé abandonné', 'Eau')  # Sector vide hors référentiel
        self.sector('Hydraulique', 'Hydraulique')  # « Eau » sera fusionnée dans la Category existante
        self.coso.sectors.add(Category.objects.get(name='Eau'))

        self.align()

        cms.refresh_from_db(), forage.refresh_from_db(), hangar.refresh_from_db(), teachers.refresh_from_db()
        self.assertEqual((cms.sector.name, cms.sector.category.name), (CMS, TYPE_SECTOR[CMS]))
        self.assertEqual(cms.works_type.name, 'Construction')
        self.assertEqual(cms.title, 'Construction CMS')
        self.assertEqual((forage.sector.name, forage.sector.category.name), (FORAGE, 'Hydraulique'))
        self.assertEqual(forage.works_type.name, 'Construction')
        self.assertEqual(hangar.sector.name, 'Hangars de marché (type cantonal)')
        self.assertIsNone(hangar.works_type)
        # sans type MIS : le libellé reste son Sector
        self.assertEqual((teachers.sector.name, teachers.sector.category.name),
                         ('Formation des enseignants', 'Education'))

        categories = set(Category.objects.values_list('name', flat=True))
        self.assertFalse({'Eau', 'Marché et commerce'} & categories)
        self.assertIn('Hydraulique', categories)
        self.assertEqual(list(self.coso.sectors.values_list('name', flat=True)), ['Hydraulique'])
        self.assertFalse(Sector.objects.filter(name__in=['Construction CMS', 'Libellé abandonné', 'Hangars']).exists())
        for name, sector, _ in MIS_SUBPROJECT_TYPES:
            self.assertTrue(Sector.objects.filter(name=name, category__name=sector).exists(), name)

    def test_duplicate_sectors_are_merged_on_the_mis_type(self):
        duplicate = self.sector('CMS (centre medico-social)', 'Santé')
        priority = self.priority('CMS', duplicate)
        self.align()
        priority.refresh_from_db()
        self.assertEqual(priority.sector.name, CMS)
        # l'unique Sector garde son id (pas de doublon) et prend l'orthographe exacte du MIS
        self.assertEqual(Sector.objects.filter(name__iexact='cms (centre medico-social)').count(), 0)
        self.assertEqual(Sector.objects.get(name=CMS).pk, duplicate.pk)

    def test_second_run_changes_nothing(self):
        self.priority('Construction CMS', self.sector('Construction CMS', 'Santé'))
        self.priority('Extention réseau électrique', self.sector('Extention réseau électrique', 'Electricité'))
        self.align()
        first = self.state()
        self.align()
        self.assertEqual(self.state(), first)

    def test_without_apply_nothing_is_written(self):
        self.priority('Construction CMS', self.sector('Construction CMS', 'Santé'))
        before = self.state()
        self.align(apply=False)
        self.assertEqual(self.state(), before)
