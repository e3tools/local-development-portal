from django.conf import settings

from cosomis.ui_theme import brand_palette

def overall_variables(request):
    """Function to define globals variables"""
    return {
        'OTHER_LANGUAGES': True, #Variable to define if other languages are setuped
        'MIXPANEL_TOKEN': settings.MIXPANEL_TOKEN,
        'PROGRAM_NAME': settings.PROGRAM_NAME,
        'ENVIRONNEMENT_EXECUTION': settings.ENVIRONNEMENT_EXECUTION,
        'UI_COLOR': settings.UI_COLOR,
        'UI_PRIMARY_COLOR': brand_palette()['primary'],
        'CAN_REGISTER_USERS': _can_register_users(request),
        'CAN_USE_ADMIN_TOOLS': _can_register_users(request),
        'UI_PRIMARY_DARKER_COLOR': brand_palette()['primary_darker'],
    }


def _can_register_users(request):
    user = getattr(request, 'user', None)
    if not user or not user.is_authenticated:
        return False
    # Import local : usermanager importe déjà ce module au chargement
    from usermanager.access import can_use_admin_tools
    return can_use_admin_tools(user)

