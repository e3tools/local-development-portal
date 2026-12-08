from datetime import timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone


class CommandRun(models.Model):
    """Exécution d'une commande de gestion lancée depuis le menu « Commandes / sync » (superutilisateurs).

    La commande tourne dans un PROCESSUS séparé (`manage.py run_tracked_command <id>`, priorité basse, plafond
    mémoire), pas dans le serveur web : le suivi est tenu ici, lisible par n'importe quel processus ou instance.
    Le processus écrit `heartbeat` toutes les quelques secondes ; « en cours » sans nouvelle depuis STALE_AFTER =
    interrompue (processus tué, serveur redémarré)."""
    STATUS_STARTING = "starting"
    STATUS_RUNNING = "running"
    STATUS_DONE = "done"
    STATUS_FAILED = "failed"
    STATUS_CANCELLED = "cancelled"
    STATUSES = [
        (STATUS_STARTING, "Démarrage"), (STATUS_RUNNING, "En cours"), (STATUS_DONE, "Terminée"),
        (STATUS_FAILED, "Échec"), (STATUS_CANCELLED, "Arrêtée"),
    ]
    ACTIVE_STATUSES = (STATUS_STARTING, STATUS_RUNNING)
    STALE_AFTER = timedelta(minutes=2)

    command = models.CharField(max_length=100)
    params = models.JSONField(default=dict, blank=True)   # {"args": [...], "options": {...}, "answers": [...]}
    command_line = models.TextField(blank=True)           # commande équivalente (rejouable en SSH)
    writes = models.BooleanField(default=False)           # l'exécution écrit (sinon simulation / lecture)
    status = models.CharField(max_length=20, choices=STATUSES, default=STATUS_STARTING)
    started_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    host = models.CharField(max_length=255, blank=True)   # machine qui exécute
    pid = models.IntegerField(null=True, blank=True)
    phase = models.CharField(max_length=255, blank=True)
    total = models.PositiveIntegerField(default=0)
    done = models.PositiveIntegerField(default=0)
    current = models.CharField(max_length=255, blank=True)
    log = models.TextField(blank=True)                    # fin de la sortie de la commande
    error = models.TextField(blank=True)
    peak_memory_mb = models.PositiveIntegerField(null=True, blank=True)
    cancel_requested = models.BooleanField(default=False)
    started_at = models.DateTimeField(auto_now_add=True)
    heartbeat = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-started_at", "-id"]

    def __str__(self):
        return f"{self.command} #{self.pk} ({self.status})"

    def is_active(self):
        return self.status in self.ACTIVE_STATUSES

    def is_stale(self):
        return self.is_active() and self.status == self.STATUS_RUNNING and \
            timezone.now() - self.heartbeat > self.STALE_AFTER
