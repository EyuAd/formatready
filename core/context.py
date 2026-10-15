from .models import PilotSettings
def site_context(request):
    return {'pilot': PilotSettings.current()}
