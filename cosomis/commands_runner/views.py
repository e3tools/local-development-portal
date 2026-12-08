"""Menu « Commandes / sync » (groupe « Outils d'administration » + liste d'e-mails autorisés) : choisir une commande de gestion, voir ce qu'elle fait
et ses options, la lancer en arrière-plan et suivre son avancement. Les commandes et leurs options sont décrites
dans registry.py ; l'exécution dans runner.py (processus séparé, suivi dans CommandRun)."""
from django.core.exceptions import ValidationError
from django.http import JsonResponse
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _, gettext_lazy
from django.views import generic

from administrativelevels.models import Project
from usermanager.access import AdminToolsAccessMixin

from . import registry, runner
from .models import CommandRun


class SuperuserOnlyMixin(AdminToolsAccessMixin):
    """Groupe « Outils d'administration » ET e-mail dans AUTHORIZED_USERS_FOR_USER_REGISTRATION_VIA_API ;
    superutilisateurs refusés (usermanager/access.py). Nom conservé pour les vues existantes."""


def _fmt(dt):
    return timezone.localtime(dt).strftime("%d/%m/%Y %H:%M:%S") if dt else None


def run_json(run, with_log=True):
    now = timezone.now()
    status = "interrupted" if run.is_stale() else run.status
    user = run.started_by
    command = registry.BY_NAME.get(run.command, {})
    data = {
        "id": run.id, "command": run.command, "title": command.get("title", run.command),
        "status": status, "active": status in CommandRun.ACTIVE_STATUSES,
        "writes": run.writes, "command_line": run.command_line,
        "started_at": _fmt(run.started_at), "finished_at": _fmt(run.finished_at),
        "elapsed": int(((run.finished_at or now) - run.started_at).total_seconds()),
        "silent_for": int((now - run.heartbeat).total_seconds()),
        "started_by": (user.get_full_name() or user.email) if user else "",
        "host": run.host, "phase": run.phase, "done": run.done, "total": run.total, "current": run.current,
        "error": run.error, "peak_memory_mb": run.peak_memory_mb, "cancel_requested": run.cancel_requested,
        "cancel_url": reverse("commands_runner:cancel", args=[run.id]),
    }
    if with_log:
        data["log"] = run.log
    return data


class CommandsView(SuperuserOnlyMixin, generic.TemplateView):
    template_name = "commands_runner/index.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["title"] = gettext_lazy("Commands / sync")
        wanted = self.request.GET.get("command")
        ctx["commands_config"] = {
            "commands": registry.public_commands(),
            "selected": wanted if wanted in registry.BY_NAME else "",
            "projects": [{"id": p.id, "text": p.name} for p in Project.objects.order_by("name")],
            "max_memory_mb": runner.max_memory_mb(),
            "urls": {
                "start": reverse("commands_runner:start"),
                "status": reverse("commands_runner:status"),
            },
            "i18n": {
                "starting": _("Starting"), "running": _("In progress"), "done": _("Finished"), "failed": _("Failed"),
                "cancelled": _("Stopped"), "interrupted": _("Interrupted (no news from the process)"),
                "writes": _("Writes"), "read_only": _("Simulation / read only"),
                "duration": _("Duration"), "started_by": _("started by"), "elapsed": _("duration"),
                "silent": _("last news"), "memory": _("peak memory"), "log": _("Command output"),
                "no_run": _("No run yet for this command."), "error": _("Error"), "stop": _("Stop"),
                "stop_confirm": _("Stop this command? What is already written stays written."),
                "stop_requested": _("Stop requested…"),
                "confirm_write": _("This command WRITES (database or S3). Run it?"),
                "busy": _("Another command is running: wait for it to finish (one command at a time)."),
                "all": _("(all)"), "no_option": _("No option."),
                "equivalent": _("Equivalent command"), "step": _("Step"), "choose": _("Choose a command above."),
            },
        }
        return ctx


class StartView(SuperuserOnlyMixin, generic.View):
    """POST command=<nom> + champs -> nouvelle exécution. 400 : options invalides ; 409 : une commande tourne."""

    def post(self, request, *args, **kwargs):
        command = registry.BY_NAME.get(request.POST.get("command"))
        if command is None:
            return JsonResponse({"ok": False, "message": _("Unknown command.")}, status=400)
        try:
            values = registry.clean(command, request.POST)
        except ValidationError as exc:
            errors = exc.message_dict if hasattr(exc, "error_dict") else {"__all__": exc.messages}
            return JsonResponse({"ok": False, "message": _("Invalid options."),
                                 "errors": {k: " ".join(v) for k, v in errors.items()}}, status=400)
        args, options, answers, line, writes = registry.build(command, values)
        try:
            run = runner.create_run(command["name"], args, options, answers, line, writes, request.user)
        except runner.AlreadyRunning as exc:
            return JsonResponse({"ok": False, "message": _("Another command is running: wait for it to finish "
                                                           "(one command at a time)."),
                                 "run": run_json(exc.run, with_log=False)}, status=409)
        return JsonResponse({"ok": True, "run": run_json(run)})


class StatusView(SuperuserOnlyMixin, generic.View):
    """GET ?command= : exécution en cours (toutes commandes), dernière exécution et historique de la commande."""

    def get(self, request, *args, **kwargs):
        active = [runner.check_startup(r) for r in
                  CommandRun.objects.filter(status__in=CommandRun.ACTIVE_STATUSES).select_related("started_by")]
        active = next((r for r in active if r.is_active() and not r.is_stale()), None)
        name = request.GET.get("command") or ""
        runs = list(CommandRun.objects.filter(command=name).select_related("started_by")[:10]) if name else []
        return JsonResponse({
            "active": run_json(active) if active else None,
            "runs": [run_json(r, with_log=(i == 0)) for i, r in enumerate(runs)],
        })


class CancelView(SuperuserOnlyMixin, generic.View):
    def post(self, request, *args, **kwargs):
        run = CommandRun.objects.filter(pk=kwargs["pk"]).first()
        if run is None:
            return JsonResponse({"ok": False}, status=404)
        run = runner.request_cancel(run)
        return JsonResponse({"ok": True, "run": run_json(run, with_log=False)})
