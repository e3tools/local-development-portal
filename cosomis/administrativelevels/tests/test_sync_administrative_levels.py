"""1_syncvillagegeneral : niveaux administratifs lus dans l'API du SIG (get-administrative-levels-for-pdl) au lieu de
CouchDB. Création, mise à jour, parent introuvable, niveaux absents du SIG non supprimés, SIG en erreur. L'API du SIG
est simulée."""
import contextlib
import io
from decimal import Decimal
from unittest import mock

import requests
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings

from administrativelevels.models import AdministrativeLevel as A


def mis_level(id, name, type, parent_id=None, is_headquarters=False, latitude=None, longitude=None):
    return {'id': id, 'name': name, 'type': type, 'parent_id': parent_id, 'is_headquarters': is_headquarters,
            'latitude': latitude, 'longitude': longitude}


MIS_LEVELS = [
    mis_level(1, 'TOGO', 'Country'),
    mis_level(10, 'SAVANES', 'Region', parent_id=1),
    mis_level(11, 'OTI', 'Prefecture', parent_id=10),
    mis_level(12, 'OTI 2', 'Commune', parent_id=11),
    mis_level(13, 'LOKO', 'Canton', parent_id=12),
    mis_level(14, 'KEREKETE', 'Village', parent_id=13, is_headquarters=True, latitude='10.123456', longitude='0.654321'),
    mis_level(15, 'TOMONGUE', 'Village', parent_id=13),
    mis_level(99, 'ORPHELIN', 'Village', parent_id=98),  # parent inconnu du SIG et du PDL
]


def mis_response(payload, status_code=200):
    response = mock.Mock(status_code=status_code, text='')
    response.json.return_value = payload
    return response


@override_settings(MIS_URL='https://mis.example', MIS_API_KEY='key')
class SyncAdministrativeLevelsTests(TestCase):

    def run_command(self, payload=MIS_LEVELS, *args, response=None):
        out = io.StringIO()
        with mock.patch('administrativelevels.mis_administrative_levels.requests.post',
                        return_value=response or mis_response(payload)) as post, contextlib.redirect_stdout(out):
            call_command('1_syncvillagegeneral', *args, stdout=out, stderr=io.StringIO())
        return out.getvalue(), post

    def test_creates_the_tree_from_the_mis(self):
        output, post = self.run_command(MIS_LEVELS, '--apply')

        self.assertEqual(post.call_args.args[0],
                         'https://mis.example/api/administrativelevels/get-administrative-levels-for-pdl/')
        self.assertEqual(post.call_args.kwargs['json'], {'token': 'key'})
        self.assertFalse(A.objects.filter(type__iexact='Country').exists())
        region = A.objects.get(no_sql_db_id='10')
        self.assertIsNone(region.parent)  # « Country » n'existe pas dans le PDL
        village = A.objects.get(no_sql_db_id='14')
        self.assertEqual(village.parent.no_sql_db_id, '13')
        self.assertEqual(village.parent.parent.parent.parent, region)
        self.assertTrue(village.is_headquarters)
        self.assertEqual((village.latitude, village.longitude), (Decimal('10.123456'), Decimal('0.654321')))
        self.assertFalse(A.objects.filter(no_sql_db_id='99').exists())
        self.assertIn('ORPHELIN', output)

    def test_updates_existing_levels_and_never_deletes(self):
        canton = A.objects.create(name='LOKO', type='Canton', no_sql_db_id='13')
        village = A.objects.create(name='KEREKET', type='Village', parent=canton, no_sql_db_id='15',
                                   latitude=Decimal('9.000000'), longitude=Decimal('1.000000'))
        pdl_only = A.objects.create(name='ANCIEN VILLAGE', type='Village', parent=canton, no_sql_db_id='500')

        output, _ = self.run_command(MIS_LEVELS, '--apply')

        village.refresh_from_db()
        self.assertEqual(village.name, 'TOMONGUE')
        # le SIG n'a pas de coordonnées pour ce village : celles du PDL sont gardées
        self.assertEqual((village.latitude, village.longitude), (Decimal('9.000000'), Decimal('1.000000')))
        self.assertTrue(A.objects.filter(pk=pdl_only.pk).exists())
        self.assertIn('ANCIEN VILLAGE', output)
        self.assertEqual(A.objects.filter(no_sql_db_id='13').count(), 1)

        output, _ = self.run_command(MIS_LEVELS, '--apply')
        self.assertIn('Créés : 0', output)
        self.assertIn('Mis à jour : 0', output)

    def test_adopts_a_pdl_level_without_mis_id_instead_of_duplicating_it(self):
        region = A.objects.create(name='SAVANES', type='Region', no_sql_db_id='10')
        manual = A.objects.create(name='OTI', type='Prefecture', parent=region, no_sql_db_id=None)
        # même place qu'un autre niveau du SIG : conflit signalé, rien n'est forcé
        A.objects.create(name='OTI 2', type='Commune', parent=manual, no_sql_db_id='600')
        levels = MIS_LEVELS + [mis_level(600, 'OTI 2', 'Commune', parent_id=11)]

        output, _ = self.run_command(levels, '--apply')

        manual.refresh_from_db()
        self.assertEqual(manual.no_sql_db_id, '11')
        self.assertEqual(A.objects.filter(name='OTI', type='Prefecture').count(), 1)
        self.assertEqual(A.objects.filter(name='OTI 2', type='Commune').count(), 1)
        self.assertIn('Rattachés au SIG (même nom, parent et type, sans identifiant SIG) : 1', output)
        self.assertIn('Conflits non traités (nom, parent et type déjà pris par un autre niveau du PDL) : 1', output)

    def test_dry_run_writes_nothing(self):
        self.run_command(MIS_LEVELS)
        self.assertFalse(A.objects.exists())

    def test_mis_errors_change_nothing(self):
        A.objects.create(name='LOKO', type='Canton', no_sql_db_id='13')
        for response in (mis_response([], 200), mis_response({'detail': 'x'}, 400)):
            with self.assertRaises(CommandError):
                self.run_command(None, '--apply', response=response)
        with mock.patch('administrativelevels.mis_administrative_levels.requests.post',
                        side_effect=requests.ConnectionError), self.assertRaises(CommandError):
            call_command('1_syncvillagegeneral', '--apply', stdout=io.StringIO())
        self.assertEqual(list(A.objects.values_list('name', flat=True)), ['LOKO'])
