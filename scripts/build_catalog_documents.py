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
from catalog_example_context import EXAMPLE_CONTEXT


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
        'supervisor': 'Supervisor: Dr Morgan Example', 'submission_date': 'Submission date: November 2026',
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
        'Worked example — fictional scenario', 'Subtitle')
    document.add_paragraph(
        'Replace the prompts with your own work. Check your department\u2019s current guidelines. '
        'This outline does not prescribe citation style or institutional requirements.' if kind == 'starter' else
        'Fictional scenario and synthetic data. This worked example illustrates structure and reasoning; '
        'it is not a full submission, verified research or institutional guidance.')
    for section_index, section in enumerate(entry['sections']):
        document.add_heading(section['heading'], 1)
        if kind == 'starter':
            document.add_paragraph(f"[Write your {section['heading'].lower()} here. Explain the points relevant to your project, support claims with appropriate evidence, and follow your department's instructions.]")
        else:
            document.add_paragraph(section['example'])
            if section_index == 0:
                document.add_paragraph(EXAMPLE_CONTEXT[entry['key']][0])
            if section_index == len(entry['sections']) - 1:
                document.add_paragraph(EXAMPLE_CONTEXT[entry['key']][1])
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
    # Three visual groups: institution, document identity, author/submission.
    cover_values = list(cover_details(entry, kind).values())
    cover_paragraphs = final.paragraphs[:len(cover_values)]
    before = [18, 0, 0, 0, 64, 38, 0, 0, 30]
    after = [6, 4, 4, 0, 14, 6, 6, 0, 0]
    for index, paragraph in enumerate(cover_paragraphs):
        fmt = paragraph.paragraph_format
        fmt.line_spacing = 1.0
        fmt.first_line_indent = Cm(0)
        fmt.space_before = Pt(before[index])
        fmt.space_after = Pt(after[index])
        fmt.keep_with_next = index not in (3, 4, 8)
        if index == 4:
            paragraph.style = final.styles['Title']
        for run in paragraph.runs:
            run.font.name = entry['rules']['body']['font']
            run.font.size = Pt(24 if index == 4 else 12 if index == 0 else 11)
            run.font.bold = index in (0, 4)
            run.font.color.rgb = RGBColor(0, 0, 0)
    label = cover_paragraphs[0].insert_paragraph_before('EDITABLE STARTER' if kind == 'starter' else 'ILLUSTRATIVE EXAMPLE')
    label.paragraph_format.alignment = cover_paragraphs[0].paragraph_format.alignment
    label.paragraph_format.space_before = Pt(10)
    label.paragraph_format.space_after = Pt(8)
    for run in label.runs:
        run.font.size = Pt(9); run.font.name = entry['rules']['body']['font']
    document_type = cover_paragraphs[4].insert_paragraph_before(entry['name'])
    document_type.paragraph_format.alignment = cover_paragraphs[0].paragraph_format.alignment
    document_type.paragraph_format.space_before = Pt(52)
    document_type.paragraph_format.space_after = Pt(10)
    cover_paragraphs[4].paragraph_format.space_before = Pt(0)
    for run in document_type.runs:
        run.font.size = Pt(11); run.font.name = entry['rules']['body']['font']
    # Examples have two deliberate body pages, with headings and cached page
    # numbers derived from that structure and checked by the rendering gate.
    body_headings = [p for p in final.paragraphs if p.style.name == 'Heading 1']
    if kind == 'example':
        body_headings[3].paragraph_format.page_break_before = True
    # Seed a linked TOC cache for the deliberate body pages, numbered from
    # 1 after the preliminary section. Word can rebuild the real TOC field
    # as the student's document grows.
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
        number = OxmlElement('w:t'); number.text = '2' if kind == 'example' and index > 3 else '1'; run.append(number)
        if index < len(body_headings):
            run.append(OxmlElement('w:br'))
        toc._p.insert(toc._p.index(end_run), run)
    toc.paragraph_format.line_spacing = 1.5
    width = final.sections[0].page_width - final.sections[0].left_margin - final.sections[0].right_margin
    from docx.enum.text import WD_TAB_ALIGNMENT, WD_TAB_LEADER
    toc.paragraph_format.tab_stops.add_tab_stop(width, WD_TAB_ALIGNMENT.RIGHT, WD_TAB_LEADER.DOTS)
    from docx.text.paragraph import Paragraph
    previous = toc
    guide = [
        ('How to use this starter' if kind == 'starter' else 'About this example', True),
        ('Replace every bracketed field, then write your own content under the section headings. Remove optional cover fields that your department does not require.' if kind == 'starter' else 'The institution, people, scenario and data in this document are fictional. Use the organisation and reasoning as a reference, then develop your own evidence and analysis.', False),
        ('The section names are tailored to this document type. Your department may require additional sections, a particular citation style or a different order.', False),
        ('After editing in Word, update the entire table of contents so that headings and page numbers match your final document.', False),
    ]
    for text, bold in guide:
        node = OxmlElement('w:p'); previous._p.addnext(node)
        paragraph = Paragraph(node, toc._parent)
        paragraph.paragraph_format.space_before = Pt(30 if bold else 8)
        paragraph.paragraph_format.space_after = Pt(4)
        paragraph.paragraph_format.first_line_indent = Cm(0)
        paragraph.paragraph_format.line_spacing = 1.15
        run = paragraph.add_run(text); run.bold = bold
        run.font.name = entry['rules']['body']['font']; run.font.size = Pt(12 if bold else 10)
        previous = paragraph
    final.save(output)
    return output


if __name__ == '__main__':
    for entry in entries():
        for kind in ('starter', 'example'):
            build(entry, kind)
        print(entry['key'], flush=True)
