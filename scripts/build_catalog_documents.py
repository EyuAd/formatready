"""Author original catalog DOCX files. Run with the bundled document runtime.

PDFs are rendered separately with the document skill's render_docx.py.
"""
import sys
from pathlib import Path
from docx import Document
from docx.shared import Pt, RGBColor, Cm

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core.catalog import entries
from core.engine import inspect, format_document


def build(entry, kind):
    document = Document()
    document.core_properties.title = entry['name'] + (' starter' if kind == 'starter' else ' example')
    document.core_properties.author = 'FormatReady'
    for style_name in ('Title', 'Subtitle', 'Heading 1', 'Heading 2', 'Heading 3', 'Normal'):
        style = document.styles[style_name]
        style.font.name = entry['rules']['body']['font']
        style.font.color.rgb = RGBColor(0, 0, 0)
        style.paragraph_format.widow_control = True
        for border in list(style.element.xpath('.//w:pBdr')):
            border.getparent().remove(border)
    document.styles['Title'].font.size = Pt(22)
    document.add_paragraph(entry['name'].replace(' · ', ' '), 'Title')
    document.add_paragraph('[Your document title]' if kind == 'starter' else entry['topic'], 'Subtitle')
    document.add_paragraph(
        'General-purpose starter | FormatReady v1.0' if kind == 'starter' else
        'Abbreviated filled example', 'Subtitle')
    document.add_paragraph(
        'Replace the prompts with your own work. Check your department\u2019s current guidelines. '
        'This outline does not prescribe citation style or institutional requirements.' if kind == 'starter' else
        'Fictional scenario and synthetic data. This short example illustrates structure; '
        'it is not a full submission, verified research or institutional guidance.')
    for section in entry['sections']:
        document.add_heading(section['heading'], 1)
        if kind == 'starter':
            document.add_paragraph(f"[Write your {section['heading'].lower()} here. Explain the points relevant to your project, support claims with appropriate evidence, and follow your department's instructions.]")
        else:
            document.add_paragraph(section['example'])
    if kind == 'starter' or not entry.get('omit_source_note'):
        document.add_heading('Sources and supporting material', 1)
        document.add_paragraph(
            '[Add verified sources in the citation style your department requires. Attach only relevant, permitted supporting material.]' if kind == 'starter' else
            'Original fictional example created by FormatReady. Replace illustrative content with your own evidence and verified sources.')
    output = ROOT / 'static' / 'catalog' / 'v1' / entry['key'] / f'{kind}.docx'
    source = ROOT / '.vercel' / 'catalog-source.docx'
    source.parent.mkdir(exist_ok=True)
    document.save(source)
    inspection = inspect(source)
    assert not inspection['blocked'], entry['key']
    headings = {str(h['index']): h['level'] for h in inspection['headings']}
    format_document(source, output, entry['rules'], headings, {})
    source.unlink()
    # The engine applies body typography to all non-heading runs. Restore the
    # semantic title block without changing the published body/heading rules.
    final = Document(output)
    for paragraph in final.paragraphs[:3]:
        fmt = paragraph.paragraph_format
        fmt.first_line_indent = Cm(0)
        fmt.line_spacing = 1.0
        fmt.space_before = Pt(0)
        fmt.space_after = Pt(8)
        for run in paragraph.runs:
            run.font.size = Pt(22 if paragraph.style.name == 'Title' else 11)
            run.font.bold = paragraph.style.name == 'Title'
            run.font.italic = False
    final.save(output)
    return output


if __name__ == '__main__':
    for entry in entries():
        for kind in ('starter', 'example'):
            build(entry, kind)
        print(entry['key'], flush=True)
