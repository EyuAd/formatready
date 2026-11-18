from .models import PilotSettings
from django.urls import reverse

def site_context(request):
    route = request.resolver_match.url_name if request.resolver_match else ''
    staff_mode = request.path.startswith('/staff/')
    items = [
        ('', 'Overview', 'home', 'overview'),
        ('', 'Documents', 'file', 'documents'),
        ('Library', 'Browse templates', 'template', 'templates'),
        ('Library', 'My templates', 'saved', 'personal_templates'),
        ('Library', 'Template finder', 'search', 'start_guide'),
    ]
    if staff_mode:
        items = [
            ('Administration', 'Overview', 'home', 'staff_dashboard'),
            ('Administration', 'Documents', 'file', 'staff_documents'),
            ('Administration', 'Payments', 'card', 'staff_payments'),
            ('Administration', 'Templates', 'template', 'staff_templates'),
            ('Administration', 'Users', 'users', 'staff_users'),
            ('Administration', 'Audit log', 'audit', 'staff_audit'),
            ('Administration', 'Settings', 'settings', 'staff_settings'),
        ]
        permissions = {'staff_templates': 'core.view_academictemplate', 'staff_users': 'auth.view_user',
                       'staff_audit': 'core.view_paymentaudit', 'staff_settings': 'core.change_pilotsettings'}
        items = [item for item in items if request.user.has_perm(permissions.get(item[3], 'core.view_order'))]
    active = {'new_order':'documents', 'order':'documents', 'headings':'documents',
              'payment':'documents', 'delete':'documents', 'template':'templates',
              'verify':'staff_payments', 'staff_template':'staff_templates',
              'template_create':'personal_templates', 'template_edit':'personal_templates'}.get(route, route)
    return {'pilot': PilotSettings.current(), 'staff_mode': staff_mode,
            'account_active': route == 'account', 'help_active': route == 'help',
            'navigation': [{'section': section, 'label': label, 'icon': icon,
                            'url': reverse(name), 'active': name == active}
                           for section, label, icon, name in items]}
