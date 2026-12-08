"""Simulation par défaut, écriture avec --apply, pour les commandes de synchronisation qui écrivent dans la base
du LDP (1_ à 9_, sync_subprojects_from_api, update_subprojects_attachments_by_api_mis).

Sans --apply, la commande s'exécute ENTIÈREMENT (mêmes lectures CouchDB / API MIS, mêmes messages, mêmes
compteurs) dans une transaction annulée à la fin : rien n'est écrit dans la base. Ces commandes n'écrivent que
dans la base du LDP (CouchDB et le MIS sont seulement lus), donc l'annulation suffit à ne rien changer.

Le module commence par `_` : Django ne le prend pas pour une commande.
"""
import functools

from django.db import transaction


class _Rollback(Exception):
    pass


def add_apply_argument(parser):
    parser.add_argument(
        '--apply', action='store_true', default=False,
        help="Écrire dans la base. Sans cette option : simulation (la commande s'exécute puis tout est annulé).",
    )


def dry_run_unless_apply(handle):
    """Décorateur de `Command.handle` : sans --apply, exécute la commande dans une transaction annulée."""

    @functools.wraps(handle)
    def wrapper(self, *args, **options):
        if options.get('apply'):
            self.stdout.write(self.style.WARNING("--apply : les changements sont ÉCRITS dans la base."))
            return handle(self, *args, **options)

        self.stdout.write(self.style.WARNING(
            "SIMULATION (sans --apply) : la commande s'exécute, puis tous ses changements sont annulés."))
        try:
            with transaction.atomic():
                handle(self, *args, **options)
                raise _Rollback
        except _Rollback:
            pass
        self.stdout.write(self.style.WARNING(
            "SIMULATION terminée : aucun changement écrit dans la base. Relancer avec --apply pour écrire."))
        return None

    return wrapper
