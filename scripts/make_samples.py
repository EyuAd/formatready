"""Generate synthetic fixtures. No student research or personal data."""
import base64
import io
from pathlib import Path
import zipfile
import struct
import zlib
from docx import Document
from docx.shared import Inches
from docx.enum.section import WD_SECTION_START
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.opc.constants import RELATIONSHIP_TYPE as RT

ROOT = Path(__file__).resolve().parent.parent
def make_sample(destination):
    doc = Document()
    doc.add_heading('1 Introduction', level=1)
    doc.add_paragraph('This is a demonstration document for testing formatting. It does not contain research findings or a real student submission.')
    doc.add_paragraph('The sample includes headings, a table, an embedded image, a hyperlink, a reference list, a footnote, a citation field, an equation and multiple sections.')
    doc.add_paragraph('1.1 About this sample')
    doc.add_paragraph('This unstyled heading is intentionally included so you can confirm its level. This sentence contains bold and italic text for a preservation check.').add_run(' Emphasis is preserved.').italic=True
    table=doc.add_table(rows=1, cols=3)
    for cell,text in zip(table.rows[0].cells,['Item','Purpose','Example']): cell.text=text
    for values in [('Table','Preserve structure','Three columns'),('Image','Preserve media','Embedded test image'),('Reference','Preserve content','Sample reference')]:
        for cell,text in zip(table.add_row().cells,values): cell.text=text
    # Small PNG is only a document-fixture image, never a UI asset.
    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind+data))
    png=b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',32,24,8,2,0,0,0))+chunk(b'IDAT',zlib.compress((b'\x00'+b'\x28\x68\xbb'*32)*24))+chunk(b'IEND',b'')
    doc.add_picture(io.BytesIO(png), width=Inches(.4))
    doc.add_paragraph('Figure 1. Embedded image for preservation testing.',style='Caption')
    p=doc.add_paragraph('A demonstration hyperlink: ')
    link=OxmlElement('w:hyperlink'); link.set(qn('r:id'),p.part.relate_to('https://example.com',RT.HYPERLINK,is_external=True))
    run=OxmlElement('w:r'); text=OxmlElement('w:t'); text.text='Example documentation'; run.append(text); link.append(run); p._p.append(link)
    p=doc.add_paragraph('A sentence with a sample footnote')
    run=OxmlElement('w:r'); ref=OxmlElement('w:footnoteReference'); ref.set(qn('w:id'),'1'); run.append(ref); p._p.append(run)
    p=doc.add_paragraph('Sample equation: ')
    math=OxmlElement('m:oMath'); mr=OxmlElement('m:r'); mt=OxmlElement('m:t'); mt.text='x = y + 1'; mr.append(mt); math.append(mr); p._p.append(math)
    p=doc.add_paragraph('Sample citation field: ')
    fld=OxmlElement('w:fldSimple'); fld.set(qn('w:instr'),' CITATION Demo2026 '); run=OxmlElement('w:r'); text=OxmlElement('w:t'); text.text='(Demonstration, 2026)'; run.append(text); fld.append(run); p._p.append(fld)
    doc.add_section(WD_SECTION_START.NEW_PAGE)
    doc.add_heading('2 Formatting demonstration',level=1)
    doc.add_paragraph('This second section checks that section breaks survive formatting. No academic content should be added, removed or rewritten.')
    doc.add_heading('References',level=1)
    doc.add_paragraph('Demonstration author. (2026). Sample reference for layout testing only. Not a real publication.')
    doc.add_paragraph('Example Organization. (2026). A second demonstration reference. https://example.com')
    destination.parent.mkdir(parents=True,exist_ok=True); doc.save(destination)
    # Add an actual footnote part, relation and content type without flattening the doc.
    from lxml import etree as E
    with zipfile.ZipFile(destination) as z: parts={name:z.read(name) for name in z.namelist()}
    parts['word/footnotes.xml']=b'<?xml version="1.0" encoding="UTF-8"?><w:footnotes xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:footnote w:type="separator" w:id="-1"><w:p><w:r><w:separator/></w:r></w:p></w:footnote><w:footnote w:type="continuationSeparator" w:id="0"><w:p><w:r><w:continuationSeparator/></w:r></w:p></w:footnote><w:footnote w:id="1"><w:p><w:r><w:t>Sample footnote text that must survive unchanged.</w:t></w:r></w:p></w:footnote></w:footnotes>'
    rels=E.fromstring(parts['word/_rels/document.xml.rels']); E.SubElement(rels,'{http://schemas.openxmlformats.org/package/2006/relationships}Relationship',Id='rIdFixtureFootnote',Type=RT.FOOTNOTES,Target='footnotes.xml'); parts['word/_rels/document.xml.rels']=E.tostring(rels)
    types=E.fromstring(parts['[Content_Types].xml']); E.SubElement(types,'{http://schemas.openxmlformats.org/package/2006/content-types}Override',PartName='/word/footnotes.xml',ContentType='application/vnd.openxmlformats-officedocument.wordprocessingml.footnotes+xml'); parts['[Content_Types].xml']=E.tostring(types)
    with zipfile.ZipFile(destination,'w',zipfile.ZIP_DEFLATED) as z:
        for name,data in parts.items(): z.writestr(name,data)
    return destination

if __name__ == '__main__':
    target=make_sample(ROOT/'samples'/'formatready-demo.docx')
    with zipfile.ZipFile(target) as z: parts={name:z.read(name) for name in z.namelist()}
    parts['word/document.xml']=parts['word/document.xml'].replace(b'<w:body>',b'<w:body><w:p><w:ins w:id="1" w:author="Sample"><w:r><w:t>Tracked insertion for rejection testing.</w:t></w:r></w:ins></w:p>')
    with zipfile.ZipFile(ROOT/'samples'/'manual-review-demo.docx','w',zipfile.ZIP_DEFLATED) as z:
        for name,data in parts.items(): z.writestr(name,data)
    print('Created synthetic sample and manual-review fixtures.')
