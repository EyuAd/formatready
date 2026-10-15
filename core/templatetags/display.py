from django import template
from core.rules import COVER_FIELDS
register = template.Library()

@register.filter
def field_labels(values):
    return ', '.join(COVER_FIELDS.get(value, value) for value in values)

@register.filter
def number_style(value):
    return {'lowerRoman':'i, ii, iii','upperRoman':'I, II, III','decimal':'1, 2, 3','none':'No new numbering'}.get(value, value)
