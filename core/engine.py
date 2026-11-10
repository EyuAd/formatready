"""Loss-minimizing OOXML formatting: untouched package parts remain byte-identical.

No network, Office automation, macros or reconstruction of document content.
All archive/XML input is treated as untrusted, including uploaded templates.
"""
import hashlib
import struct
import re
import zipfile
import posixpath
from copy import deepcopy
from pathlib import PurePosixPath
from urllib.parse import urlparse, unquote
from lxml import etree as E

W = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
R = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
PKG = 'http://schemas.openxmlformats.org/package/2006/relationships'
CT = 'http://schemas.openxmlformats.org/package/2006/content-types'
NS = {'w': W, 'r': R}
MAX_ZIP = 20 * 1024 * 1024
MAX_EXPANDED = 100 * 1024 * 1024

class DocumentError(Exception):
    pass

def xml(data):
    if b'<!DOCTYPE' in data.upper() or b'<!ENTITY' in data.upper():
        raise DocumentError('Documents containing XML entity declarations are not supported.')
    try:
        return E.fromstring(data, E.XMLParser(resolve_entities=False, no_network=True, load_dtd=False, huge_tree=False))
    except E.XMLSyntaxError as exc:
        raise DocumentError('This document contains unreadable XML. Save a new DOCX copy in Word and try again.') from exc

def serialize(node):
    return E.tostring(node, encoding='UTF-8', xml_declaration=True, standalone=True)

def q(tag):
    return '{' + W + '}' + tag

def el(tag, **attrs):
    return E.Element(q(tag), {q(k): str(v) for k, v in attrs.items()})

def prop(parent, tag, **attrs):
    child = parent.find(q(tag))
    if child is None:
        child = el(tag)
        parent.append(child)
    for key, value in attrs.items():
        child.set(q(key), str(value))
    return child

def ppr(p):
    node = p.find(q('pPr'))
    if node is None:
        node = el('pPr')
        p.insert(0, node)
    return node

def paragraph_text(p):
    return ''.join(p.itertext()) if p.tag == 'none' else ''.join(p.xpath('.//w:t/text()', namespaces=NS))

def package(path):
    if path.stat().st_size > MAX_ZIP:
        raise DocumentError('Choose a DOCX file smaller than 20 MB.')
    try:
        with zipfile.ZipFile(path) as archive:
            entries = archive.infolist()
            if len(entries) > 2000 or len(entries) != len({x.filename.casefold() for x in entries}):
                raise DocumentError('This archive has too many or duplicate entries.')
            total = 0
            for item in entries:
                name = item.filename
                parts = PurePosixPath(unquote(name)).parts
                if '\\' in name or ':' in name or name.startswith('/') or '..' in parts or '\x00' in name:
                    raise DocumentError('Unsafe document archive paths are not accepted.')
                if item.flag_bits & 1 or item.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                    raise DocumentError('Encrypted or unsupported DOCX archives are not accepted.')
                total += item.file_size
                if item.file_size > 25 * 1024 * 1024 or total > MAX_EXPANDED or item.file_size / max(item.compress_size, 1) > 250:
                    raise DocumentError('This document expands beyond the safe processing limit.')
            data = {x.filename: archive.read(x) for x in entries if not x.is_dir()}
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError) as exc:
        raise DocumentError('This is not a readable DOCX file. Save it as Word Document (.docx).') from exc
    if not {'[Content_Types].xml', '_rels/.rels', 'word/document.xml', 'word/styles.xml'} <= data.keys():
        raise DocumentError('This file is missing required Word document parts.')
    types = xml(data['[Content_Types].xml'])
    main_type = types.xpath('string(/*/*[@PartName="/word/document.xml"]/@ContentType)')
    if main_type != 'application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml':
        raise DocumentError('Only standard .docx documents are supported, not templates or macro-enabled files.')
    for name, contents in data.items():
        if name.endswith(('.xml', '.rels')):
            parsed = xml(contents)
            if name.startswith('word/'):
                field_code = ' '.join(parsed.xpath('//w:instrText/text() | //w:fldSimple/@w:instr', namespaces=NS))
                if re.search(r'\b(DDEAUTO|DDE|INCLUDETEXT|INCLUDEPICTURE|DATABASE|LINK)\b', field_code, re.I):
                    raise DocumentError('Fields that load external content are not supported. Remove those fields from a copy before uploading.')
        if name.endswith('.rels'):
            for rel in xml(contents):
                target = rel.get('Target', '')
                if rel.get('TargetMode') == 'External':
                    if not rel.get('Type', '').endswith('/hyperlink') or urlparse(target).scheme.lower() not in ('https', 'http', 'mailto'):
                        raise DocumentError('External linked content is not supported. Embed linked images or objects before uploading.')
                elif target.startswith(('/', '\\')) or '\\' in target or urlparse(target).scheme:
                    raise DocumentError('Unsafe document relationship paths are not supported.')
                else:
                    base = posixpath.dirname(name).replace('/_rels', '')
                    if base == '_rels':
                        base = ''
                    resolved = posixpath.normpath(posixpath.join(base, unquote(target)))
                    if resolved.startswith('../'):
                        raise DocumentError('A document relationship points outside the archive.')
    return data

def inspect(path):
    parts = package(path)
    root = xml(parts['word/document.xml'])
    if root.tag != q('document'):
        raise DocumentError('Strict or nonstandard Word XML requires a standard DOCX copy.')
    blocked = []
    names = ' '.join(parts).lower()
    if any(x in names for x in ('vbaproject', 'embeddings/', 'activex/', '_xmlsignatures/')):
        blocked.append('Embedded objects, macros or digital signatures need manual review. Save a copy without them to continue.')
    unsupported = {'altChunk': 'Imported HTML content', 'ins': 'Tracked insertions', 'del': 'Tracked deletions',
                   'moveFrom': 'Tracked moves', 'sdt': 'Content controls', 'object': 'Embedded objects'}
    for tag, label in unsupported.items():
        if root.find('.//' + q(tag)) is not None:
            blocked.append(label + ' need manual review before automatic formatting.')
    instructions = ' '.join(root.xpath('//w:instrText/text() | //w:fldSimple/@w:instr', namespaces=NS))
    if re.search(r'\b(DDEAUTO|DDE|INCLUDETEXT|INCLUDEPICTURE|DATABASE|LINK)\b', instructions, re.I):
        blocked.append('Fields that load external content are not supported.')
    style_root = xml(parts['word/styles.xml'])
    style_levels = {}
    for style in style_root.findall(q('style')):
        level = style.find('./' + q('pPr') + '/' + q('outlineLvl'))
        sid = style.get(q('styleId'))
        if level is not None and level.get(q('val')) in ('0','1','2'):
            style_levels[sid] = int(level.get(q('val'))) + 1
        else:
            match = re.fullmatch(r'Heading([123])', sid or '', re.I)
            if match:
                style_levels[sid] = int(match[1])
    headings = []
    body = root.find(q('body'))
    paragraphs = body.findall(q('p'))
    for i, p in enumerate(paragraphs):
        text = paragraph_text(p).strip()
        style = p.find('./' + q('pPr') + '/' + q('pStyle'))
        sid = style.get(q('val')) if style is not None else ''
        level = style_levels.get(sid)
        if not text or len(text) > 180:
            continue
        confident = level is not None
        if not level and len(text) < 100:
            match = re.match(r'^(\d+(?:\.\d+){0,2})[.\s]+\S', text)
            if match:
                level = min(3, match.group(1).count('.') + 1)
            elif text.lower() in ('abstract','introduction','background','methodology','results','discussion','conclusion','references','bibliography','appendices'):
                level = 1
            elif len(text.split()) <= 10 and (text.isupper() or p.find('.//' + q('b')) is not None):
                level = 2
        if level:
            headings.append({'index': str(i), 'text': text, 'level': level, 'confident': confident})
    warnings = []
    if 'word/footnotes.xml' in parts or 'word/endnotes.xml' in parts:
        warnings.append('Footnotes and endnotes are preserved. Check their placement in Word.')
    if root.xpath('//*[local-name()="oMath"]'):
        warnings.append('Equations are preserved unchanged. Check equation spacing in Word.')
    if len(root.findall('.//' + q('sectPr'))) > 1:
        warnings.append('Existing section breaks are preserved. Check section transitions and numbering.')
    if re.search(r'\b(CITATION|BIBLIOGRAPHY)\b', instructions, re.I):
        warnings.append('Citation fields are preserved. Review reference formatting in Word.')
    if root.find('.//' + q('txbxContent')) is not None:
        warnings.append('Text boxes are preserved; their internal formatting is unchanged.')
    if not headings:
        warnings.append('No likely headings were found. You can still format the body; add Word heading styles if you need a table of contents.')
    if len(headings) > 300:
        blocked.append('More than 300 possible headings need manual review.')
    return {'headings': headings[:300], 'blocked': blocked, 'warnings': warnings,
            'paragraphs': len(paragraphs), 'tables': len(root.findall('.//' + q('tbl'))),
            'images': sum(x.startswith('word/media/') for x in parts),
            'sections': len(root.findall('.//' + q('sectPr')))}

def set_font(runprops, font, size):
    fonts = prop(runprops, 'rFonts', ascii=font, hAnsi=font, eastAsia=font, cs=font)
    for name in ('asciiTheme','hAnsiTheme','eastAsiaTheme','csTheme'):
        fonts.attrib.pop(q(name), None)
    prop(runprops, 'sz', val=round(size * 2))
    prop(runprops, 'szCs', val=round(size * 2))

def style_paragraph(p, rules, level=None, reference=False):
    b = rules['body']
    fmt = rules['headings'][str(level)] if level else b
    pp = ppr(p)
    # Do not replace content runs or paragraph properties containing section breaks.
    if level:
        prop(pp, 'pStyle', val='Heading' + str(level))
        prop(pp, 'outlineLvl', val=level - 1)
        prop(pp, 'keepNext', val=1)
        prop(pp, 'pageBreakBefore', val=int(fmt.get('page_break_before', False)))
    prop(pp, 'jc', val='left' if level or reference else b['alignment'])
    spacing = rules['references']['line_spacing'] if reference else b['line_spacing']
    prop(pp, 'spacing', before=round(fmt['space_before_pt'] * 20), after=round(fmt['space_after_pt'] * 20), line=round(spacing * 240), lineRule='auto')
    # Preserve list indentation and numbering.
    if pp.find(q('numPr')) is None:
        indent = prop(pp, 'ind')
        for key in ('firstLine','hanging','left'):
            indent.attrib.pop(q(key), None)
        if reference:
            amount = round(rules['references']['hanging_cm'] * 567)
            indent.set(q('left'), str(amount))
            indent.set(q('hanging'), str(amount))
        else:
            indent.set(q('firstLine'), '0' if level else str(round(b['first_line_cm'] * 567)))
    # Restrict to this paragraph's own runs; preserve equation and text-box internals.
    for run in p.xpath('./w:r | ./w:hyperlink/w:r', namespaces=NS):
        rp = run.find(q('rPr'))
        if rp is None:
            rp = el('rPr')
            run.insert(0, rp)
        set_font(rp, b['font'], fmt['size_pt'])
        if level:
            prop(rp, 'b', val=int(fmt['bold']))

def text_paragraph(text, size=12, bold=False, center=False):
    p = el('p')
    pp = ppr(p)
    prop(pp, 'jc', val='center' if center else 'left')
    prop(pp, 'spacing', after=240)
    r = el('r'); rp = el('rPr'); set_font(rp, 'Times New Roman', size)
    if bold:
        prop(rp, 'b', val=1)
    r.append(rp); t = el('t'); t.text = text; r.append(t); p.append(r)
    return p

def field_paragraph(instruction, placeholder=''):
    p = el('p')
    for kind in ('begin', 'instruction', 'separate', 'text', 'end'):
        r = el('r')
        if kind == 'instruction':
            node = el('instrText'); node.set('{http://www.w3.org/XML/1998/namespace}space', 'preserve'); node.text = instruction
        elif kind == 'text':
            node = el('t'); node.text = placeholder
        else:
            node = el('fldChar', fldCharType=kind)
            if kind == 'begin':
                node.set(q('dirty'), 'true')
        r.append(node); p.append(r)
    return p

def content_fingerprint(root):
    # Text, embedded object references and field instructions must survive unchanged.
    return (root.xpath('//w:t/text()', namespaces=NS),
            root.xpath('//@r:embed | //@r:id | //@r:link', namespaces=NS),
            root.xpath('//w:instrText/text()', namespaces=NS))

def cover_logo(parts, root, rels, types, logo):
    """Embed a normalized PNG without reserializing any original package parts."""
    if len(logo) > 96 * 1024 or len(logo) < 32 or logo[:8] != b'\x89PNG\r\n\x1a\n' or logo[12:16] != b'IHDR':
        raise DocumentError('The institution logo is not a supported PNG.')
    width, height = struct.unpack('>II', logo[16:24])
    if not (1 <= width <= 384 and 1 <= height <= 384):
        raise DocumentError('The institution logo exceeds the supported dimensions.')
    number = 1
    while f'word/media/formatready-logo-{number}.png' in parts or any(r.get('Id') == f'rIdFormatReadyLogo{number}' for r in rels):
        number += 1
    name = f'word/media/formatready-logo-{number}.png'
    rid = f'rIdFormatReadyLogo{number}'
    parts[name] = logo
    E.SubElement(rels, '{' + PKG + '}Relationship', Id=rid, Type=R + '/image', Target=name.removeprefix('word/'))
    E.SubElement(types, '{' + CT + '}Override', PartName='/' + name, ContentType='image/png')
    extent = 900000  # 2.5 cm bounding box, preserving the original aspect ratio.
    cx, cy = round(extent * width / max(width, height)), round(extent * height / max(width, height))
    drawing_id = max([0] + [int(v) for v in root.xpath('//*[local-name()="docPr"]/@id') if v.isdigit()]) + 1
    return xml(f'''<w:p xmlns:w="{W}" xmlns:r="{R}" xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture">
      <w:pPr><w:spacing w:after="240"/><w:jc w:val="center"/></w:pPr><w:r><w:drawing>
      <wp:inline distT="0" distB="0" distL="0" distR="0"><wp:extent cx="{cx}" cy="{cy}"/>
      <wp:docPr id="{drawing_id}" name="Institution logo" descr="Institution logo"/>
      <wp:cNvGraphicFramePr><a:graphicFrameLocks noChangeAspect="1"/></wp:cNvGraphicFramePr>
      <a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:pic>
      <pic:nvPicPr><pic:cNvPr id="0" name="Institution logo"/><pic:cNvPicPr/></pic:nvPicPr>
      <pic:blipFill><a:blip r:embed="{rid}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>
      <pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr>
      </pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing></w:r></w:p>'''.encode())


def format_document(source, output, rules, heading_map, cover, logo=b''):
    parts = package(source)
    inspection = inspect(source)
    if inspection['blocked']:
        raise DocumentError('This document requires manual review before formatting.')
    root = xml(parts['word/document.xml']); body = root.find(q('body'))
    before = content_fingerprint(root)
    original_paragraphs = body.findall(q('p'))
    reference_mode = False
    for i, p in enumerate(original_paragraphs):
        level = int(heading_map.get(str(i), 0))
        if level not in (0,1,2,3):
            raise DocumentError('Invalid heading level.')
        if level:
            reference_mode = paragraph_text(p).strip().casefold() == rules['references']['heading'].casefold()
        elif str(i) in heading_map:
            prop(ppr(p), 'pStyle', val='Normal')
            prop(ppr(p), 'outlineLvl', val=9)
        style_paragraph(p, rules, level or None, reference_mode and not level and rules['references']['enabled'])
    # Verify content before adding a cover/TOC; no content is reconstructed.
    if content_fingerprint(root) != before:
        raise DocumentError('Content preservation check failed; the original file is safe.')
    styles = xml(parts['word/styles.xml'])
    normal = next((s for s in styles if s.get(q('styleId')) == 'Normal'), None)
    if normal is not None:
        rp = prop(normal, 'rPr'); set_font(rp, rules['body']['font'], rules['body']['size_pt'])
    for level in ('1','2','3'):
        sid = 'Heading' + level
        style = next((s for s in styles if s.get(q('styleId')) == sid), None)
        if style is None:
            style = el('style', type='paragraph', styleId=sid); styles.append(style)
            prop(style, 'name', val='heading ' + level); prop(style, 'basedOn', val='Normal')
        pp = prop(style, 'pPr'); prop(pp, 'outlineLvl', val=int(level)-1)
        rp = prop(style, 'rPr'); set_font(rp, rules['body']['font'], rules['headings'][level]['size_pt'])
        prop(rp, 'b', val=int(rules['headings'][level]['bold']))
    normalize_properties(styles)
    parts['word/styles.xml'] = serialize(styles)
    section_nodes = root.findall('.//' + q('sectPr'))
    if not section_nodes:
        section_nodes = [el('sectPr')]; body.append(section_nodes[0])
    relpath = 'word/_rels/document.xml.rels'
    rels = xml(parts[relpath]) if relpath in parts else E.Element('{' + PKG + '}Relationships', nsmap={None: PKG})
    types = xml(parts['[Content_Types].xml'])
    cover_nodes = []
    if rules['cover']['enabled']:
        if logo:
            cover_nodes.append(cover_logo(parts, root, rels, types, logo))
        for key in rules['cover']['fields']:
            value = cover.get(key, '').strip()
            if value:
                cover_nodes.append(text_paragraph(value, 20 if key == 'title' else 12, key == 'title', True))
        if rules['cover'].get('layout') == 'left':
            for node in cover_nodes:
                prop(ppr(node), 'jc', val='left')
        if cover_nodes and rules['toc']:
            p = el('p'); run = el('r'); run.append(el('br', type='page')); p.append(run); cover_nodes.append(p)
    has_toc = any('TOC ' in x for x in root.xpath('//w:instrText/text() | //w:fldSimple/@w:instr', namespaces=NS))
    if rules['toc'] and not has_toc:
        cover_nodes.append(text_paragraph('Table of contents', 16, True))
        cover_nodes.append(field_paragraph(' TOC \\o "1-3" \\h \\z \\u ', 'Update this table of contents in Word: right-click here and choose Update Field, then Update entire table.'))
    if cover_nodes:
        preliminary = deepcopy(section_nodes[0])
        for child in list(preliminary):
            if child.tag in (q('headerReference'), q('footerReference'), q('titlePg')):
                preliminary.remove(child)
        prop(preliminary, 'type', val='nextPage')
        p = el('p'); ppr(p).append(preliminary); cover_nodes.append(p)
        for index, node in enumerate(cover_nodes):
            body.insert(index, node)
        section_nodes.insert(0, preliminary)
    added_footers = 0
    for index, section in enumerate(section_nodes):
        page = rules['page']; size = (11906,16838) if page['size']=='A4' else (12240,15840)
        existing_size = section.find(q('pgSz'))
        landscape = existing_size is not None and existing_size.get(q('orient')) == 'landscape'
        prop(section, 'pgSz', w=size[1] if landscape else size[0], h=size[0] if landscape else size[1])
        prop(section, 'pgMar', **{key:round(value * 567) for key,value in page['margins_cm'].items()})
        preliminary = bool(cover_nodes) and index == 0
        fmt = rules['numbering']['preliminary' if preliminary else 'main']
        if fmt == 'none':
            continue
        number = prop(section, 'pgNumType', fmt=fmt)
        if preliminary or index == int(bool(cover_nodes)):
            number.set(q('start'), '1')
        else:
            number.attrib.pop(q('start'), None)
        # Existing footer content is never overwritten. Append page field when needed.
        footrefs = section.findall(q('footerReference'))
        for ref in footrefs:
            rid = ref.get('{' + R + '}id')
            relationship = next((r for r in rels if r.get('Id') == rid), None)
            if relationship is not None:
                partname = posixpath.normpath(posixpath.join('word', relationship.get('Target','')))
                if partname in parts:
                    footer = xml(parts[partname])
                    fields = ' '.join(footer.xpath('//w:instrText/text() | //w:fldSimple/@w:instr',namespaces=NS))
                    if not re.search(r'\bPAGE\b',fields):
                        pagep = field_paragraph(' PAGE ', '')
                        prop(ppr(pagep),'jc',val='center'); footer.append(pagep)
                        parts[partname]=serialize(footer)
        if not footrefs:
            partnum = index + 1
            while f'word/footerFormatReady{partnum}.xml' in parts:
                partnum += 1
            name = f'footerFormatReady{partnum}.xml'
            rid = 'rIdFormatReady' + str(partnum)
            while any(r.get('Id') == rid for r in rels):
                rid += 'x'
            footer = el('ftr'); pagep = field_paragraph(' PAGE ', '')
            prop(ppr(pagep), 'jc', val='center'); footer.append(pagep)
            parts['word/' + name] = serialize(footer)
            ref = el('footerReference', type='default'); ref.set('{' + R + '}id', rid); section.insert(0,ref)
            E.SubElement(rels, '{' + PKG + '}Relationship', Id=rid, Type=R + '/footer', Target=name)
            E.SubElement(types, '{' + CT + '}Override', PartName='/word/' + name, ContentType='application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml')
            added_footers += 1
    parts[relpath] = serialize(rels); parts['[Content_Types].xml'] = serialize(types)
    normalize_properties(root)
    parts['word/document.xml'] = serialize(root)
    if 'word/settings.xml' in parts:
        settings = xml(parts['word/settings.xml']); prop(settings, 'updateFields', val='true'); parts['word/settings.xml'] = serialize(settings)
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, 'w', zipfile.ZIP_DEFLATED) as archive:
        for name, data in parts.items():
            archive.writestr(name, data)
    # Re-read the saved package, then derive the preview from these saved bytes.
    saved = package(output)
    saved_root = xml(saved['word/document.xml'])
    report = {'changes': [f"{rules['page']['size']} page size and configured margins applied; existing landscape sections kept.",
                f"{rules['body']['font']}, {rules['body']['size_pt']} pt; line and paragraph spacing applied to body paragraphs.",
                f"{sum(int(v)>0 for v in heading_map.values())} confirmed headings styled.",
                'Original tables, media, hyperlinks, citations, equations and note parts preserved.',
                'Reference-list layout applied where the configured reference heading was confirmed.' ],
              'warnings': inspection['warnings'] + ['Existing footer content is preserved. Check numbering in sections with existing footers.',
                'Table of contents and page fields need updating in Word. Select all (Ctrl+A), press F9, and choose Update entire table. On Mac, use Cmd+A then Fn+F9. Update header/footer fields separately if needed.'],
              'preview_kind': 'structure', 'pdf_status': 'unavailable', 'fields_updated': False,
              'output_sha256': hashlib.sha256(output.read_bytes()).hexdigest()}
    if cover_nodes:
        report['changes'].append('Cover details and a preliminary section added; original section breaks preserved.')
    if rules['toc']:
        report['changes'].append('A real Word table-of-contents field is included.')
    report['preview'] = structure_preview(saved_root)
    return report

def normalize_properties(root):
    # OOXML property child ordering matters to strict Word readers.
    orders = {
        'pPr': 'pStyle keepNext keepLines pageBreakBefore framePr widowControl numPr suppressLineNumbers pBdr shd tabs suppressAutoHyphens kinsoku wordWrap overflowPunct topLinePunct autoSpaceDE autoSpaceDN bidi adjustRightInd snapToGrid spacing ind contextualSpacing mirrorIndents suppressOverlap jc textDirection textAlignment textboxTightWrap outlineLvl divId cnfStyle rPr sectPr pPrChange',
        'rPr': 'rStyle rFonts b bCs i iCs caps smallCaps strike dstrike outline shadow emboss imprint noProof snapToGrid vanish webHidden color spacing w kern position sz szCs highlight u effect bdr shd fitText vertAlign rtl cs em lang eastAsianLayout specVanish oMath rPrChange',
        'sectPr': 'headerReference footerReference footnotePr endnotePr type pgSz pgMar paperSrc pgBorders lnNumType pgNumType cols formProt vAlign noEndnote titlePg textDirection bidi rtlGutter docGrid printerSettings sectPrChange',
    }
    for tag, names in orders.items():
        ranks={q(name):i for i,name in enumerate(names.split())}
        for node in root.iter(q(tag)):
            node[:]=sorted(node,key=lambda child:ranks.get(child.tag,999))

def structure_preview(root):
    """An honest, text-only structural preview; never claims pagination fidelity."""
    items = []
    for child in root.find(q('body')):
        if child.tag == q('p'):
            text = paragraph_text(child)
            if text:
                style = child.find('./' + q('pPr') + '/' + q('pStyle'))
                sid = style.get(q('val'), '') if style is not None else ''
                items.append({'kind':'heading' if sid.startswith('Heading') else 'paragraph', 'text':text[:10000]})
            if child.xpath('.//*[local-name()="drawing" or local-name()="pict"]'):
                items.append({'kind':'note','text':'Figure preserved in the Word document.'})
            if child.xpath('.//*[local-name()="oMath"]'):
                items.append({'kind':'note','text':'Equation preserved in the Word document.'})
        elif child.tag == q('tbl'):
            rows = [[paragraph_text(cell)[:2000] for cell in row.findall(q('tc'))] for row in child.findall(q('tr'))]
            items.append({'kind':'table','rows':rows[:50]})
        if len(items) >= 400:
            items.append({'kind':'note','text':'Preview shortened. The Word file contains the complete document.'}); break
    return items
