"""Charakterbogen als PDF (Charakterbogen › Als PDF): setzt core/sheet_export.py mit ReportLab auf A4.

Kopf mit Ausweisbild, Kampfwerte, Attribute und Fertigkeiten nebeneinander, Angriffe, Zauber, Merkmale,
Ausrüstung, Persönlichkeit und Notizen. Schriften und Farben wie im Handbuch (utils/manual_pdf.py).
"""
from datetime import date
from pathlib import Path

from core import sheet_export
from utils.manual_pdf import ACCENT, INK, MUTED, _fonts, markup

LINE = '#c9cde3'
SHADE = '#f1f2fa'


def _styles():
    from reportlab.lib.colors import HexColor
    from reportlab.lib.styles import ParagraphStyle
    regular, bold = _fonts()
    body = ParagraphStyle('SheetBody', fontName=regular, fontSize=9, leading=12, textColor=HexColor(INK))
    return {
        'body': body,
        'small': ParagraphStyle('SheetSmall', parent=body, fontSize=7.5, leading=9.5, textColor=HexColor(MUTED)),
        'name': ParagraphStyle('SheetName', parent=body, fontName=bold, fontSize=22, leading=26,
                               textColor=HexColor(ACCENT)),
        'subtitle': ParagraphStyle('SheetSub', parent=body, fontSize=11, leading=14, textColor=HexColor(MUTED),
                                   spaceAfter=4),
        'section': ParagraphStyle('SheetSection', parent=body, fontName=bold, fontSize=12, leading=15,
                                  textColor=HexColor(ACCENT), spaceBefore=10, spaceAfter=4, keepWithNext=True),
        'value': ParagraphStyle('SheetValue', parent=body, fontName=bold, fontSize=12, leading=14, alignment=1),
        'label': ParagraphStyle('SheetLabel', parent=body, fontSize=7, leading=8.5, alignment=1,
                                textColor=HexColor(MUTED)),
        'feature': ParagraphStyle('SheetFeature', parent=body, spaceAfter=3),
    }


class Pixels:
    """Ausweisbild als Flowable: ein Bild (PIL) wird eingebettet, Pixelzeilen als kleine Quadrate gemalt."""

    def __new__(cls, rows, side):
        from reportlab.platypus import Flowable

        class _Pixels(Flowable):
            def __init__(self):
                super().__init__()
                self.rows, self.side = rows, side
                self.width = self.height = side

            def draw(self):
                from reportlab.lib.colors import Color, HexColor
                canvas = self.canv
                canvas.setFillColor(HexColor(SHADE))
                canvas.setStrokeColor(HexColor(LINE))
                canvas.roundRect(0, 0, self.side, self.side, 4, stroke=1, fill=1)
                if hasattr(self.rows, 'tobytes'):
                    from reportlab.lib.utils import ImageReader
                    canvas.drawImage(ImageReader(self.rows), 0, 0, self.side, self.side, mask='auto')
                    return
                count = max(1, len(self.rows))
                cell = self.side / count
                for y, row in enumerate(self.rows):
                    for x, px in enumerate(row):
                        if px is None or (len(px) > 3 and px[3] == 0):
                            continue
                        alpha = (px[3] / 255) if len(px) > 3 else 1
                        canvas.setFillColor(Color(px[0] / 255, px[1] / 255, px[2] / 255, alpha=alpha))
                        canvas.rect(x * cell, self.side - (y + 1) * cell, cell + 0.15, cell + 0.15, stroke=0, fill=1)
        return _Pixels()


def _table(rows, widths, header=True, align_right=()):
    from reportlab.lib.colors import HexColor
    from reportlab.platypus import Table, TableStyle
    regular, bold = _fonts()
    table = Table(rows, colWidths=widths, repeatRows=1 if header else 0)
    style = [('FONTNAME', (0, 0), (-1, -1), regular), ('FONTSIZE', (0, 0), (-1, -1), 8.5),
             ('TEXTCOLOR', (0, 0), (-1, -1), HexColor(INK)), ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
             ('LINEBELOW', (0, 0), (-1, -1), 0.4, HexColor(LINE)), ('TOPPADDING', (0, 0), (-1, -1), 2),
             ('BOTTOMPADDING', (0, 0), (-1, -1), 2), ('LEFTPADDING', (0, 0), (-1, -1), 3),
             ('RIGHTPADDING', (0, 0), (-1, -1), 3)]
    if header:
        style += [('FONTNAME', (0, 0), (-1, 0), bold), ('BACKGROUND', (0, 0), (-1, 0), HexColor(SHADE)),
                  ('TEXTCOLOR', (0, 0), (-1, 0), HexColor(ACCENT))]
    for col in align_right:
        style.append(('ALIGN', (col, 0), (col, -1), 'CENTER'))
    table.setStyle(TableStyle(style))
    return table


def _p(text, style):
    from reportlab.platypus import Paragraph
    return Paragraph(markup(text), style)


def _header(data, styles, width):
    from reportlab.platypus import Table, TableStyle
    side = 3.2 * 28.35
    facts = [[_p(f'**{label}:** {value}', styles['body'])] for label, value in data['facts']]
    text = [[_p(data['name'], styles['name'])], [_p(data['subtitle'], styles['subtitle'])]] + facts
    inner = Table(text, colWidths=[width - side - 12])
    inner.setStyle(TableStyle([('LEFTPADDING', (0, 0), (-1, -1), 0), ('TOPPADDING', (0, 0), (-1, -1), 0),
                               ('BOTTOMPADDING', (0, 0), (-1, -1), 1)]))
    cells = [Pixels(data['portrait'], side) if data['portrait'] is not None else '', inner]
    outer = Table([cells], colWidths=[side + 12, width - side - 12])
    outer.setStyle(TableStyle([('VALIGN', (0, 0), (-1, -1), 'TOP'), ('LEFTPADDING', (0, 0), (-1, -1), 0)]))
    return outer


def _combat(data, styles, width):
    from reportlab.lib.colors import HexColor
    from reportlab.platypus import Table, TableStyle
    cells = [[_p(value, styles['value']), _p(label, styles['label'])] for label, value in data['combat']]
    count = len(cells)
    boxes = []
    for value, label in cells:
        box = Table([[value], [label]], colWidths=[width / count - 6])
        box.setStyle(TableStyle([('BOX', (0, 0), (-1, -1), 0.6, HexColor(LINE)),
                                 ('BACKGROUND', (0, 0), (-1, -1), HexColor(SHADE)),
                                 ('TOPPADDING', (0, 0), (-1, -1), 3), ('BOTTOMPADDING', (0, 0), (-1, -1), 3)]))
        boxes.append(box)
    row = Table([boxes], colWidths=[width / count] * count)
    row.setStyle(TableStyle([('LEFTPADDING', (0, 0), (-1, -1), 2), ('RIGHTPADDING', (0, 0), (-1, -1), 2),
                             ('VALIGN', (0, 0), (-1, -1), 'TOP')]))
    return row


def _abilities_and_skills(data, width):
    from reportlab.platypus import Table, TableStyle
    left_w, right_w = width * 0.46, width * 0.5
    abilities = [['Attribut', 'Wert', 'Mod.', 'Rettungswurf']] + [
        [name, str(score), mod, save + (f' {sheet_export.TRAINED}' if trained else '')]
        for name, score, mod, save, trained in data['abilities']]
    skills = [['Fertigkeit', 'Attr.', 'Bonus', 'Übung']] + [list(row) for row in data['skills']]
    left = _table(abilities, [left_w * 0.42, left_w * 0.16, left_w * 0.16, left_w * 0.26], align_right=(1, 2, 3))
    right = _table(skills, [right_w * 0.46, right_w * 0.16, right_w * 0.18, right_w * 0.2], align_right=(1, 2, 3))
    both = Table([[left, right]], colWidths=[width * 0.49, width * 0.51])
    both.setStyle(TableStyle([('VALIGN', (0, 0), (-1, -1), 'TOP'), ('LEFTPADDING', (0, 0), (-1, -1), 0),
                              ('RIGHTPADDING', (0, 0), (-1, -1), 4)]))
    return both


def _spells(info, styles):
    out = []
    if info['ability']:
        out.append(_p(f"**Zauberattribut:** {info['ability']} · **Zauber-SG:** {info['dc']} · "
                      f"**Zauberangriff:** {info['attack']}", styles['body']))
    if info['race_line']:
        out.append(_p(info['race_line'], styles['body']))
    if info['slots']:
        out.append(_p('**Zauberplätze:** ' + ' · '.join(f'Grad {lvl}: {cur}/{top}' for lvl, cur, top in info['slots']),
                      styles['body']))
    for level, names in sorted(info['spells'].items()):
        label = 'Zaubertricks' if level == 0 else f'Grad {level}'
        shown = [n + (' (Volk)' if n in info['race'] else '') for n in names]
        out.append(_p(f'**{label}:** ' + ', '.join(shown), styles['feature']))
    return out


def story(data, width):
    """Flowables des Bogens (ohne Dokument), für build_sheet und Tests."""
    from reportlab.platypus import Spacer
    styles = _styles()
    out = [_header(data, styles, width), Spacer(1, 8), _combat(data, styles, width),
           _p('Attribute und Fertigkeiten', styles['section']), _abilities_and_skills(data, width)]
    out.append(_p(f'{sheet_export.SKILL_MARKS[1]} geübt, {sheet_export.SKILL_MARKS[2]} Expertise', styles['small']))
    if data['attacks']:
        out.append(_p('Angriffe', styles['section']))
        rows = [['Waffe', 'Angriff', 'Schaden', 'Hinweis']] + [list(row) for row in data['attacks']]
        out.append(_table(rows, [width * 0.3, width * 0.12, width * 0.25, width * 0.33], align_right=(1,)))
    if data['spellcasting']:
        out.append(_p('Zauber', styles['section']))
        out += _spells(data['spellcasting'], styles)
    if data['resources'] or data['conditions']:
        out.append(_p('Ressourcen und Zustände', styles['section']))
        if data['resources']:
            out.append(_p(' · '.join(data['resources']), styles['body']))
        if data['conditions']:
            out.append(_p('**Zustände:** ' + ', '.join(data['conditions']), styles['body']))
    if data['features']:
        out.append(_p('Merkmale', styles['section']))
        for name, desc in data['features']:
            out.append(_p(f'**{name}**' + (f' – {desc}' if desc else ''), styles['feature']))
    out.append(_p('Ausrüstung', styles['section']))
    if data['equipment']:
        rows = [['Gegenstand', 'Menge', 'Regeln', 'Status']] + [
            [_p(name, styles['body']), str(qty), _p(rule, styles['small']), status]
            for name, qty, rule, status in data['equipment']]
        out.append(_table(rows, [width * 0.3, width * 0.09, width * 0.43, width * 0.18], align_right=(1,)))
    out.append(_p(f"**Münzen:** {data['currency']}", styles['body']))
    if data['proficiencies'] or data['languages']:
        out.append(_p('Übung und Sprachen', styles['section']))
        if data['proficiencies']:
            out.append(_p('**Übung:** ' + ', '.join(data['proficiencies']), styles['body']))
        if data['languages']:
            out.append(_p('**Sprachen:** ' + ', '.join(data['languages']), styles['body']))
    if data['personality']:
        out.append(_p('Persönlichkeit', styles['section']))
        for label, text in data['personality']:
            out.append(_p(f'**{label}:** {text}', styles['feature']))
    if data['notes'].strip():
        out.append(_p('Notizen', styles['section']))
        for line in data['notes'].strip().splitlines():
            out.append(_p(line or ' ', styles['feature']))
    return out


def build_sheet(character, target, version=''):
    """Schreibt den Charakterbogen als PDF nach target und gibt den Pfad zurück."""
    from reportlab.lib.colors import HexColor
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import cm
    from reportlab.platypus import SimpleDocTemplate
    data = sheet_export.sheet(character)
    regular, _bold = _fonts()
    margin = 1.4 * cm
    stamp = date.today().strftime('%d.%m.%Y')

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont(regular, 7.5)
        canvas.setFillColor(HexColor(MUTED))
        canvas.drawString(margin, 0.8 * cm, f"DnD Lokal · Charakterbogen {data['name']} · Stand {stamp}"
                          + (f' · Version {version}' if version else ''))
        canvas.drawRightString(A4[0] - margin, 0.8 * cm, f'Seite {doc.page}')
        canvas.restoreState()

    doc = SimpleDocTemplate(str(target), pagesize=A4, leftMargin=margin, rightMargin=margin, topMargin=margin,
                            bottomMargin=margin + 0.4 * cm, title=f"Charakterbogen {data['name']}",
                            author='DnD Lokal', subject=data['subtitle'])
    doc.build(story(data, A4[0] - 2 * margin), onFirstPage=footer, onLaterPages=footer)
    return Path(target)
