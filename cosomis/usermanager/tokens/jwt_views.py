from django.shortcuts import redirect
from django.contrib.auth.decorators import login_required
from usermanager.tokens.jwt import create_token_for_user
from django.contrib.auth import get_user_model
User = get_user_model()


@login_required
def generate_token_view(request):
    user = request.user
    
    token = create_token_for_user(user.id)

    return redirect('usermanager:token')

