from django import template
from core.rules import COVER_FIELDS
from django.utils import timezone
register = template.Library()

@register.filter
def field_labels(values):
    return ', '.join(COVER_FIELDS.get(value, value) for value in values)

@register.filter
def number_style(value):
    return {'lowerRoman':'i, ii, iii','upperRoman':'I, II, III','decimal':'1, 2, 3','none':'No new numbering'}.get(value, value)

@register.inclusion_tag('components/icon.html')
def icon(name, extra=''):
    return {'icon_name':name, 'icon_class':extra}

@register.filter
def initials(user):
    name = user.get_full_name() or user.get_username()
    return ''.join(word[0] for word in name.split()[:2]).upper()[:2]

@register.filter
def order_state(order):
    if order.expires_at <= timezone.now():
        return {'label':'Expired', 'tone':'gray', 'icon':'clock', 'action':'View details'}
    if order.status == 'ready' and order.payment_status == 'paid':
        return {'label':'Download available', 'tone':'blue', 'icon':'check', 'action':'Download'}
    return {
        'headings':{'label':'Needs your input','tone':'amber','icon':'alert','action':'Continue setup'},
        'ready':{'label':'Ready for review','tone':'green','icon':'check','action':'Review document'},
        'queued':{'label':'In the queue','tone':'gray','icon':'clock','action':'View progress'},
        'processing':{'label':'Processing','tone':'blue','icon':'clock','action':'View progress'},
        'failed':{'label':'Processing failed','tone':'red','icon':'alert','action':'Review issue'},
        'manual_review':{'label':'Needs review','tone':'amber','icon':'alert','action':'Review issue'},
    }.get(order.status, {'label':order.get_status_display(),'tone':'gray','icon':'file','action':'View details'})

@register.filter
def payment_tone(value):
    return {'paid':'green','pending':'amber','rejected':'red'}.get(value,'gray')
