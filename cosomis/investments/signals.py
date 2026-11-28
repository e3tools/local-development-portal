from django.core.exceptions import ObjectDoesNotExist
from django.db.models.signals import pre_save
from django.dispatch import receiver

from .models import Package


@receiver(pre_save, sender=Package)
def reset_acknowledgement_on_status_change(sender, instance, **kwargs):
    """A new answer on a positioning is unread again for the partner. E-mails
    are sent by the submit / review actions (usermanager/emails.py)."""
    if not instance.pk:
        return
    try:
        old_status = sender.objects.only("status").get(pk=instance.pk).status
    except ObjectDoesNotExist:
        return
    if old_status != instance.status:
        instance.acknowledge_by_investor = False
