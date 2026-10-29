"""Upgrade only unchanged original catalog rules; preserve edits and order snapshots."""
import hashlib
import json
from django.db import migrations

ORIGINAL_RULE_HASHES = {'action-research': '2b1fd388e163294552fc84f831fa5f8e9bcb16153d34aba802ed99c7e6dc5547',
 'business-report': '0fd04d9c122e40ecb7323854d6edfc85c7dfe40c235899bc3e1e3b13920552d7',
 'capstone-project': '0fd04d9c122e40ecb7323854d6edfc85c7dfe40c235899bc3e1e3b13920552d7',
 'case-study': '2b1fd388e163294552fc84f831fa5f8e9bcb16153d34aba802ed99c7e6dc5547',
 'community-service': 'b978441ca161b6a2711be2df369845386784277f489ef10048bcefa71c328c2c',
 'conference-paper': 'f44b4035ca129de3e0eaaa06751e9cb221712cd63bb1e7959a685f61b26fb008',
 'data-analysis': '0fd04d9c122e40ecb7323854d6edfc85c7dfe40c235899bc3e1e3b13920552d7',
 'doctoral-dissertation': '700baeeb90d7a84dc851c6a187d99775be981adeda0f33867986f0374ca51f19',
 'engineering-design': '0fd04d9c122e40ecb7323854d6edfc85c7dfe40c235899bc3e1e3b13920552d7',
 'environmental-assessment': 'b978441ca161b6a2711be2df369845386784277f489ef10048bcefa71c328c2c',
 'evaluation-report': '0fd04d9c122e40ecb7323854d6edfc85c7dfe40c235899bc3e1e3b13920552d7',
 'experiment-protocol': 'bb8c9d90a515f043b912f8e43910c7f3cb853ad74e1588af8a05be8a2f0a9777',
 'feasibility-study': '0fd04d9c122e40ecb7323854d6edfc85c7dfe40c235899bc3e1e3b13920552d7',
 'fieldwork-report': 'b978441ca161b6a2711be2df369845386784277f489ef10048bcefa71c328c2c',
 'industrial-attachment': 'b978441ca161b6a2711be2df369845386784277f489ef10048bcefa71c328c2c',
 'internship-report': 'b978441ca161b6a2711be2df369845386784277f489ef10048bcefa71c328c2c',
 'lab-report': 'b978441ca161b6a2711be2df369845386784277f489ef10048bcefa71c328c2c',
 'literature-review': '2b1fd388e163294552fc84f831fa5f8e9bcb16153d34aba802ed99c7e6dc5547',
 'masters-dissertation': '700baeeb90d7a84dc851c6a187d99775be981adeda0f33867986f0374ca51f19',
 'policy-brief': 'bc00ec801f438bb27742a324776342fed0f8dfa931d2fb9391a0885aa106a4c9',
 'project-proposal': 'b978441ca161b6a2711be2df369845386784277f489ef10048bcefa71c328c2c',
 'reflective-report': 'b978441ca161b6a2711be2df369845386784277f489ef10048bcefa71c328c2c',
 'research-paper': 'f44b4035ca129de3e0eaaa06751e9cb221712cd63bb1e7959a685f61b26fb008',
 'research-proposal': 'b978441ca161b6a2711be2df369845386784277f489ef10048bcefa71c328c2c',
 'seminar-paper': '2b1fd388e163294552fc84f831fa5f8e9bcb16153d34aba802ed99c7e6dc5547',
 'software-project': '0fd04d9c122e40ecb7323854d6edfc85c7dfe40c235899bc3e1e3b13920552d7',
 'survey-report': '0fd04d9c122e40ecb7323854d6edfc85c7dfe40c235899bc3e1e3b13920552d7',
 'teaching-practice': 'b978441ca161b6a2711be2df369845386784277f489ef10048bcefa71c328c2c',
 'technical-report': '0fd04d9c122e40ecb7323854d6edfc85c7dfe40c235899bc3e1e3b13920552d7',
 'undergraduate-thesis': '700baeeb90d7a84dc851c6a187d99775be981adeda0f33867986f0374ca51f19'}
COVER_FIELDS = ['university', 'faculty', 'department', 'programme', 'title', 'student_name', 'student_id', 'supervisor', 'submission_date']


def upgrade(apps, schema_editor):
    Template = apps.get_model('core', 'AcademicTemplate')
    for template in Template.objects.using(schema_editor.connection.alias).filter(is_general=True, version='1.0', catalog_key__in=ORIGINAL_RULE_HASHES):
        digest = hashlib.sha256(json.dumps(template.rules, sort_keys=True).encode()).hexdigest()
        if digest != ORIGINAL_RULE_HASHES[template.catalog_key]:
            continue
        template.rules['cover'] = {'enabled': True, 'required_fields': ['university', 'title', 'student_name'], 'fields': COVER_FIELDS}
        template.rules['toc'] = True
        template.version = '1.1'
        template.save(update_fields=['rules', 'version'])


class Migration(migrations.Migration):
    dependencies = [('core', '0003_academictemplate_catalog_key_and_more')]
    operations = [migrations.RunPython(upgrade, migrations.RunPython.noop)]
