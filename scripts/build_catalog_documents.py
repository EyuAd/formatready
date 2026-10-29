"""Author original catalog DOCX files. Run with the bundled document runtime.

PDFs are rendered separately with the document skill's render_docx.py.
"""
import sys
from pathlib import Path
from docx import Document
from docx.shared import Pt, RGBColor, Cm
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core.catalog import entries, CATALOG_VERSION
from core.engine import inspect, format_document


def cover_details(entry, kind):
    if kind == 'starter':
        return {
            'university': '[Institution name]', 'faculty': '[School / faculty]',
            'department': '[Department]', 'programme': 'Programme: [Programme / course]',
            'title': '[Your document title]', 'student_name': 'Prepared by: [Student name]',
            'student_id': 'Registration number: [Student ID]',
            'supervisor': 'Supervisor: [Supervisor name]', 'submission_date': 'Submission date: [Date]',
        }
    return {
        'university': 'Example Institute of Higher Learning', 'faculty': 'School of Applied Studies',
        'department': 'Department of Interdisciplinary Studies', 'programme': 'Programme: Example degree programme',
        'title': entry['topic'], 'student_name': 'Prepared by: Alex Example',
        'student_id': 'Registration number: EXAMPLE/001',
        'supervisor': 'Supervisor: Dr Morgan Example', 'submission_date': 'Submission date: October 2026',
    }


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
        f'General-purpose starter | FormatReady v{CATALOG_VERSION}' if kind == 'starter' else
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
    format_document(source, output, entry['rules'], headings, cover_details(entry, kind))
    source.unlink()
    # The engine applies body typography to all non-heading runs. Restore the
    # semantic title block without changing the published body/heading rules.
    final = Document(output)
    for paragraph in final.paragraphs:
        if paragraph.style.name not in ('Title', 'Subtitle'):
            continue
        fmt = paragraph.paragraph_format
        fmt.first_line_indent = Cm(0)
        fmt.line_spacing = 1.0
        fmt.space_before = Pt(0)
        fmt.space_after = Pt(8)
        for run in paragraph.runs:
            run.font.size = Pt(22 if paragraph.style.name == 'Title' else 11)
            run.font.bold = paragraph.style.name == 'Title'
            run.font.italic = False
    # Keep the cover comfortably within the shortest supported page and use
    # semantic Title only for its title. Front matter never enters the TOC.
    cover_values = list(cover_details(entry, kind).values())
    for index, paragraph in enumerate(final.paragraphs[:len(cover_values)]):
        text = paragraph.text
        paragraph.paragraph_format.line_spacing = 1.0
        paragraph.paragraph_format.space_before = Pt(36 if index == 0 else 0)
        paragraph.paragraph_format.space_after = Pt(24 if text == cover_values[4] else 14)
        if text == cover_values[4]:
            paragraph.style = final.styles['Title']
        for run in paragraph.runs:
            run.font.name = entry['rules']['body']['font']
            run.font.size = Pt(20 if text == cover_values[4] else 12)
            run.font.bold = index == 0 or text == cover_values[4]
    # Seed a useful, linked TOC cache. All current abbreviated bodies fit one
    # page, numbered 1 after the preliminary section. It remains a real TOC
    # field: Word can rebuild it as the student's document grows.
    body_headings = [p for p in final.paragraphs if p.style.name == 'Heading 1']
    for index, paragraph in enumerate(body_headings, 1):
        start = OxmlElement('w:bookmarkStart')
        start.set(qn('w:id'), str(index))
        start.set(qn('w:name'), f'CatalogHeading{index}')
        end = OxmlElement('w:bookmarkEnd'); end.set(qn('w:id'), str(index))
        # Paragraph properties must remain the first child in valid OOXML.
        paragraph._p.insert(1 if paragraph._p.pPr is not None else 0, start)
        paragraph._p.append(end)
    toc = next(p for p in final.paragraphs if p._p.xpath('.//w:instrText[contains(text(), "TOC ")]'))
    # The engine emits separate field runs, so replace only the cached result.
    for run in list(toc._p):
        if run.tag == qn('w:r') and run.xpath('./w:t'):
            toc._p.remove(run)
    end_run = toc._p[-1]
    for index, heading in enumerate(body_headings, 1):
        link = OxmlElement('w:hyperlink'); link.set(qn('w:anchor'), f'CatalogHeading{index}')
        run = OxmlElement('w:r'); text = OxmlElement('w:t')
        text.text = heading.text; run.append(text); link.append(run)
        toc._p.insert(toc._p.index(end_run), link)
        run = OxmlElement('w:r'); tab = OxmlElement('w:tab'); run.append(tab)
        number = OxmlElement('w:t'); number.text = '1'; run.append(number)
        if index < len(body_headings):
            run.append(OxmlElement('w:br'))
        toc._p.insert(toc._p.index(end_run), run)
    toc.paragraph_format.line_spacing = 1.5
    width = final.sections[0].page_width - final.sections[0].left_margin - final.sections[0].right_margin
    from docx.enum.text import WD_TAB_ALIGNMENT, WD_TAB_LEADER
    toc.paragraph_format.tab_stops.add_tab_stop(width, WD_TAB_ALIGNMENT.RIGHT, WD_TAB_LEADER.DOTS)
    final.save(output)
    return output


if __name__ == '__main__':
    for entry in entries():
        for kind in ('starter', 'example'):
            build(entry, kind)
        print(entry['key'], flush=True)
