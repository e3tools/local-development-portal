from django.views import generic
from django.conf import settings
from django.contrib.auth import get_user_model, login as auth_login
from django.http import HttpResponseRedirect
from django.views.generic import TemplateView
from .emails import notify_moderators_of_request, send_partner_request_received
from .forms import PartnerSignupForm
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import redirect
from django.contrib import messages

from utils.mixpanel.utils import track_user_activity

User = get_user_model()


class SignupView(generic.CreateView):
    """Partner access request. The account is created signed in but not
    approved, so the person lands on the "pending" page."""
    form_class = PartnerSignupForm
    template_name = 'register.html'

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect(settings.LOGIN_REDIRECT_URL)
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        self.object = form.save()
        auth_login(self.request, self.object, backend='django.contrib.auth.backends.ModelBackend')
        send_partner_request_received(self.object)
        notify_moderators_of_request(self.object)
        track_user_activity(self.request, "UserRegistered")
        return redirect('usermanager:pending')


class PendingApprovalView(LoginRequiredMixin, TemplateView):
    template_name = 'pending_approval.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["emails_enabled"] = settings.PARTNER_EMAILS_ENABLED
        return context

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and request.user.is_approved:
            return redirect(settings.LOGIN_REDIRECT_URL)
        return super().dispatch(request, *args, **kwargs)


# class EmailVerificationView(generic.TemplateView):
#     template_name = 'email_confirmed_successfully.html'
#
#     def get_context_data(self, **kwargs):
#         context = super().get_context_data(**kwargs)
#         user = User.objects.get(confirm_email_token=self.kwargs['confirm_email_token'])
#         user.email_was_confirm = True
#         user.confirm_email_token = None
#         user.save()
#         return context
class EmailVerificationView(TemplateView):
    template_name = 'email_confirmed_successfully.html'

    def dispatch(self, request, *args, **kwargs):
        token = self.kwargs.get('confirm_email_token')

        try:
            user = User.objects.get(confirm_email_token=token, email_was_confirm=False)
            user.email_was_confirm = True
            user.confirm_email_token = None
            user.save()

            messages.success(request, "Votre adresse e-mail a été confirmée avec succès.")

            track_user_activity(self.request, "UserConfirmedEmail")

        except User.DoesNotExist:
            messages.error(request, "Le lien de vérification est invalide ou a expiré.")
            return redirect(settings.LOGIN_REDIRECT_URL)

        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['email_confirmed'] = True
        return context
