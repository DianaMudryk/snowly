from django.conf import settings
from .models import Profile, Preferences


def platform(request):
    profile = None
    prefs = None
    if request.user.is_authenticated:
        profile = Profile.objects.filter(user=request.user).first()
        if profile and profile.role == Profile.Role.CHILD:
            prefs = Preferences.objects.filter(child=profile).first()
    return {'profile': profile, 'prefs': prefs, 'demo_enabled': settings.DEMO_ENABLED}
