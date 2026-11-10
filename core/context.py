from .models import PilotSettings
from django.urls import reverse

def site_context(request):
    route = request.resolver_match.url_name if request.resolver_match else ''
    staff_mode = request.path.startswith('/staff/')
    items = [('Find my starting point', 'template', 'start_guide'), ('Overview', 'home', 'overview'), ('My documents', 'file', 'documents'),
             ('Templates', 'template', 'templates'), ('My templates', 'template', 'personal_templates'), ('Help', 'help', 'help'), ('Account', 'user', 'account')]
    if staff_mode:
        items = [('Overview', 'home', 'staff_dashboard'), ('Documents', 'file', 'staff_documents'),
                 ('Payments', 'card', 'staff_payments'), ('Templates', 'template', 'staff_templates'),
                 ('Users', 'users', 'staff_users'), ('Audit log', 'audit', 'staff_audit'),
                 ('Settings', 'settings', 'staff_settings')]
        permissions = {'staff_templates': 'core.view_academictemplate', 'staff_users': 'auth.view_user',
                       'staff_audit': 'core.view_paymentaudit', 'staff_settings': 'core.change_pilotsettings'}
        items = [item for item in items if request.user.has_perm(permissions.get(item[2], 'core.view_order'))]
    active = {'new_order':'documents', 'order':'documents', 'headings':'documents',
              'payment':'documents', 'delete':'documents', 'template':'templates',
              'verify':'staff_payments', 'staff_template':'staff_templates',
              'template_create':'personal_templates', 'template_edit':'personal_templates'}.get(route, route)
    return {'pilot': PilotSettings.current(), 'staff_mode': staff_mode,
            'navigation': [{'label':label, 'icon':icon, 'url':reverse(name), 'active':name == active}
                           for label,icon,name in items]}
