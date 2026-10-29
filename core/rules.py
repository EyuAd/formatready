from copy import deepcopy
from django.core.exceptions import ValidationError

COVER_FIELDS = {'student_name': 'Student name', 'student_id': 'Student ID / registration number', 'university': 'Institution name',
                'faculty': 'School / faculty', 'department': 'Department', 'programme': 'Programme / course',
                'title': 'Document title', 'supervisor': 'Supervisor', 'submission_date': 'Submission date'}
SAMPLE_RULES = {
    'page': {'size': 'A4', 'margins_cm': {'top': 2.5, 'bottom': 2.5, 'left': 3, 'right': 2.5}},
    'body': {'font': 'Times New Roman', 'size_pt': 12, 'line_spacing': 1.5, 'space_before_pt': 0,
             'space_after_pt': 6, 'first_line_cm': 1.0, 'alignment': 'both'},
    'headings': {'1': {'size_pt': 16, 'bold': True, 'space_before_pt': 18, 'space_after_pt': 10, 'page_break_before': True},
                 '2': {'size_pt': 14, 'bold': True, 'space_before_pt': 12, 'space_after_pt': 6},
                 '3': {'size_pt': 12, 'bold': True, 'space_before_pt': 10, 'space_after_pt': 6}},
    'cover': {'enabled': True, 'required_fields': ['title', 'student_name'], 'fields': list(COVER_FIELDS)},
    'toc': True, 'numbering': {'preliminary': 'lowerRoman', 'main': 'decimal'},
    'references': {'enabled': True, 'heading': 'References', 'hanging_cm': 1.0, 'line_spacing': 1.0}
}

def sample_rules():
    return deepcopy(SAMPLE_RULES)

def validate_rules(rules):
    try:
        if not isinstance(rules, dict) or set(rules) - set(SAMPLE_RULES):
            raise ValueError('Unknown top-level rule.')
        page, body, cover = rules['page'], rules['body'], rules['cover']
        if page['size'] not in ('A4', 'Letter'):
            raise ValueError('Page size must be A4 or Letter.')
        def bounded(value, low, high):
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
                raise ValueError('A numeric rule is outside the supported range.')
        for edge in ('top', 'bottom', 'left', 'right'):
            bounded(page['margins_cm'][edge], 0.5, 6)
        if not isinstance(body['font'], str) or not 1 <= len(body['font']) <= 80:
            raise ValueError('Enter a font name.')
        bounded(body['size_pt'], 8, 24)
        bounded(body['line_spacing'], 1, 3)
        bounded(body['first_line_cm'], 0, 3)
        for key in ('space_before_pt', 'space_after_pt'):
            bounded(body[key], 0, 72)
        if body['alignment'] not in ('left', 'right', 'center', 'both'):
            raise ValueError('Unsupported paragraph alignment.')
        for level, style in rules['headings'].items():
            if level not in ('1', '2', '3'):
                raise ValueError('Heading levels 1–3 are supported.')
            bounded(style['size_pt'], 8, 36)
            for key in ('space_before_pt', 'space_after_pt'):
                bounded(style[key], 0, 72)
            if not isinstance(style['bold'], bool) or not isinstance(style.get('page_break_before', False), bool):
                raise ValueError('Heading flags must be true or false.')
        if set(rules['headings']) != {'1', '2', '3'}:
            raise ValueError('Define heading levels 1, 2 and 3.')
        if not isinstance(cover['enabled'], bool) or not isinstance(rules['toc'], bool):
            raise ValueError('Cover and TOC flags must be true or false.')
        if set(cover['fields']) - set(COVER_FIELDS) or not set(cover['required_fields']) <= set(cover['fields']):
            raise ValueError('Invalid cover fields.')
        if rules['numbering']['preliminary'] not in ('lowerRoman', 'upperRoman', 'decimal', 'none') or rules['numbering']['main'] not in ('decimal', 'lowerRoman', 'none'):
            raise ValueError('Unsupported numbering format.')
        bounded(rules['references']['hanging_cm'], 0, 3)
        bounded(rules['references']['line_spacing'], 1, 3)
        if not isinstance(rules['references']['enabled'], bool) or not isinstance(rules['references']['heading'], str):
            raise ValueError('Invalid reference rules.')
    except (KeyError, TypeError, ValueError) as exc:
        raise ValidationError(f'Invalid formatting rules: {exc}') from exc
