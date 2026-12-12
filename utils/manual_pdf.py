"""Handbuch als PDF (Optionen › Handbuch): setzt core/manual.py mit ReportLab zu einem A4-Dokument.

Titelseite, Inhaltsverzeichnis mit Seitenzahlen, je Kapitel eine neue Seite, Bilder aus assets/manual
(PC-Ansicht über die ganze Breite, Handy-Ansicht rechts mit dem folgenden Text daneben, zwei Bilder auch
nebeneinander), Tabellen und farbige Kästen für Hinweise zu Windows-PC, Android und Tipps. Das fertige PDF wird je App-Version einmal erzeugt und zwischengespeichert.
"""
import os
import re
import threading
from pathlib import Path
from xml.sax.saxutils import escape

from core import manual
from utils.paths import resource_path, user_data_dir

ACCENT = '#5b4bb7'
INK = '#22262f'
MUTED = '#667080'
BOXES = {'pc': ('Windows-PC', '#e8f0fb', '#3b6fc2'), 'android': ('Android', '#e6f5ea', '#2e8a4a'),
         'tip': ('Tipp', '#fff4d6', '#b07a1c')}
TEXT_BLOCKS = ('p', 'h', 'list', 'steps') + tuple(BOXES)  # dürfen neben einem Handy-Bild stehen
HEADING_ROOM = 100   # pt (gut 3,5 cm): weniger Platz unten auf der Seite, dann beginnt eine Überschrift neu
SIDE_WIDTH = 0.25     # Breite eines Handy-Bildes neben Text, Anteil der Textbreite
MAX_HEIGHT = 0.45     # höchstens so viel der Seitenhöhe für ein Bild
GAP = 14
_FONTS = {}
_BUILDING = threading.Lock()


def markup(text):
    """Text für ReportLab-Absätze: XML-sicher, **fett** wird <b>fett</b>."""
    return re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', escape(str(text)))


def file_name(version=''):
    clean = re.sub(r'[^0-9A-Za-z.-]+', '-', str(version or '')).strip('-')
    return f'DnD-Lokal-Handbuch{"-" + clean if clean else ""}.pdf'


def image_path(name):
    return Path(resource_path(f'{manual.IMAGE_DIR}/{name}.jpg'))


def _kivy_font(name):
    """Pfad einer Kivy-Schrift (Roboto). kivy_data_dir stimmt auch im fertigen Windows- und Android-Paket."""
    folders = []
    try:
        import kivy
        if isinstance(getattr(kivy, 'kivy_data_dir', None), str):
            folders.append(Path(kivy.kivy_data_dir))
    except ImportError:
        pass
    try:
        import importlib.util
        spec = importlib.util.find_spec('kivy')
        if spec and spec.origin:
            folders.append(Path(spec.origin).parent / 'data')
    except (ImportError, ValueError, AttributeError):
        pass
    for folder in folders:
        path = folder / 'fonts' / name
        if path.is_file():
            return str(path)
    return None


def _fonts():
    """Roboto aus Kivy (normal und fett), sonst die mitgelieferte Vera-Schrift."""
    if _FONTS:
        return _FONTS['regular'], _FONTS['bold']
    from reportlab.lib.fonts import addMapping
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    regular = _kivy_font('Roboto-Regular.ttf') or resource_path('assets/fonts/Vera.ttf')
    bold = _kivy_font('Roboto-Bold.ttf') or regular
    pdfmetrics.registerFont(TTFont('ManualFont', regular))
    pdfmetrics.registerFont(TTFont('ManualFontBold', bold))
    addMapping('ManualFont', 0, 0, 'ManualFont')
    addMapping('ManualFont', 1, 0, 'ManualFontBold')
    addMapping('ManualFont', 0, 1, 'ManualFont')
    addMapping('ManualFont', 1, 1, 'ManualFontBold')
    _FONTS.update(regular='ManualFont', bold='ManualFontBold')
    return _FONTS['regular'], _FONTS['bold']


def _styles():
    from reportlab.lib.colors import HexColor
    from reportlab.lib.enums import TA_CENTER
    from reportlab.lib.styles import ParagraphStyle
    regular, bold = _fonts()
    body = ParagraphStyle('Body', fontName=regular, fontSize=10.5, leading=15, spaceAfter=7, textColor=HexColor(INK))
    return {
        'body': body,
        'title': ParagraphStyle('Title', parent=body, fontName=bold, fontSize=30, leading=36, alignment=TA_CENTER,
                                textColor=HexColor(ACCENT), spaceAfter=12),
        'subtitle': ParagraphStyle('Subtitle', parent=body, fontSize=13, leading=18, alignment=TA_CENTER,
                                   textColor=HexColor(MUTED)),
        'chapter': ParagraphStyle('Chapter', parent=body, fontName=bold, fontSize=22, leading=28, spaceAfter=14,
                                  textColor=HexColor(ACCENT)),
        'heading': ParagraphStyle('Heading', parent=body, fontName=bold, fontSize=13, leading=18, spaceBefore=8,
                                  spaceAfter=5, keepWithNext=True),
        'item': ParagraphStyle('Item', parent=body, spaceAfter=4),
        'caption': ParagraphStyle('Caption', parent=body, fontSize=9, leading=12, alignment=TA_CENTER,
                                  textColor=HexColor(MUTED), spaceBefore=3, spaceAfter=12),
        'box': ParagraphStyle('Box', parent=body, fontSize=10, leading=14, spaceAfter=0),
        'cell': ParagraphStyle('Cell', parent=body, fontSize=9.5, leading=12.5, spaceAfter=0),
        'cell_head': ParagraphStyle('CellHead', parent=body, fontName=bold, fontSize=9.5, leading=12.5, spaceAfter=0,
                                    textColor=HexColor(ACCENT)),
        'toc': ParagraphStyle('TOC', parent=body, fontSize=12, leading=20),
        'toc_title': ParagraphStyle('TOCTitle', parent=body, fontName=bold, fontSize=18, leading=24, spaceAfter=12,
                                    textColor=HexColor(ACCENT)),
    }


def _size(name):
    """(Breite, Höhe) des Bildes in Pixeln, oder None, wenn es fehlt."""
    path = image_path(name)
    if not path.is_file():
        return None
    from reportlab.lib.utils import ImageReader
    return ImageReader(str(path)).getSize()


def _image(name, max_width, max_height):
    """Bild auf höchstens max_width × max_height verkleinert, oder None, wenn es fehlt."""
    from reportlab.platypus import Image
    size = _size(name)
    if size is None:
        return None
    scale = min(max_width / size[0], max_height / size[1])
    return Image(str(image_path(name)), width=size[0] * scale, height=size[1] * scale)


def _figure(picture, caption):
    """Bild mit Bildunterschrift als ein Baustein, den ImageAndFlowables mit Text umfließen kann."""
    from reportlab.platypus import Flowable

    class Figure(Flowable):
        def wrap(self, avail_width, avail_height):
            self.width = picture.drawWidth
            self.caption_height = caption.wrap(self.width, avail_height)[1]
            self.height = picture.drawHeight + 4 + self.caption_height
            return self.width, self.height

        def _restrictSize(self, avail_width, avail_height):
            return self.wrap(avail_width, avail_height)

        def _unRestrictSize(self):
            pass

        def draw(self):
            picture.drawOn(self.canv, 0, self.height - picture.drawHeight)
            caption.drawOn(self.canv, 0, 0)

    return Figure()


def _box(kind, text, styles, width=None):
    from reportlab.lib.colors import HexColor
    from reportlab.platypus import Paragraph, Table, TableStyle
    label, fill, edge = BOXES[kind]
    paragraph = Paragraph(f'<font color="{edge}"><b>{label}:</b></font> {markup(text)}', styles['box'])
    table = Table([[paragraph]], colWidths=[width or '100%'])
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), HexColor(fill)),
        ('LINEBEFORE', (0, 0), (0, -1), 3, HexColor(edge)),
        ('LEFTPADDING', (0, 0), (-1, -1), 10), ('RIGHTPADDING', (0, 0), (-1, -1), 10),
        ('TOPPADDING', (0, 0), (-1, -1), 7), ('BOTTOMPADDING', (0, 0), (-1, -1), 7)]))
    table.spaceBefore, table.spaceAfter = 4, 10
    return table


CELL_PADDING = 10   # links und rechts je 5 pt


def column_widths(header, rows, width, measure=None):
    """Spaltenbreiten wie eine Browser-Tabelle: Jede Spalte bekommt mindestens ihr längstes Wort (nichts wird
    mitten im Wort umbrochen), der übrige Platz geht an die Spalten, die ohne Umbruch am meisten bräuchten.
    measure(text, head) gibt die Textbreite in pt; ohne Angabe wird nach Zeichenzahl geschätzt."""
    measure = measure or (lambda text, head: len(text) * 5.2)
    shortest, natural = [], []
    for col, title in enumerate(header):
        cells = [(str(title).replace('**', ''), True)] + [(str(row[col]).replace('**', ''), False) for row in rows]
        shortest.append(max(measure(word, head) for text, head in cells for word in (text.split() or [''])))
        natural.append(max(measure(text, head) for text, head in cells))
    shortest = [w + CELL_PADDING + 2 for w in shortest]
    natural = [max(w + CELL_PADDING + 2, low) for w, low in zip(natural, shortest)]
    if sum(natural) <= width:   # passt ohne Umbruch: Rest gleichmäßig verteilen
        extra = (width - sum(natural)) / len(natural)
        return [w + extra for w in natural]
    if sum(shortest) >= width:  # zu eng selbst für die Wörter: notfalls anteilig schrumpfen
        return [width * w / sum(shortest) for w in shortest]
    need = [high - low for high, low in zip(natural, shortest)]
    spare = width - sum(shortest)
    return [low + spare * more / sum(need) for low, more in zip(shortest, need)]


def _measure(styles):
    from reportlab.pdfbase.pdfmetrics import stringWidth
    cell, head = styles['cell'], styles['cell_head']
    return lambda text, is_head: stringWidth(text, (head if is_head else cell).fontName,
                                             (head if is_head else cell).fontSize) * (1.0 if is_head else 1.04)


def _table(block, styles, width):
    """Tabelle mit Kopfzeile (Akzentfarbe) und abwechselnd getönten Zeilen; bricht über Seiten um."""
    from reportlab.lib.colors import HexColor
    from reportlab.platypus import Paragraph, Table, TableStyle
    _kind, header, rows = block
    data = [[Paragraph(markup(cell), styles['cell_head']) for cell in header]]
    data += [[Paragraph(markup(cell), styles['cell']) for cell in row] for row in rows]
    table = Table(data, colWidths=column_widths(header, rows, width, _measure(styles)), repeatRows=1)
    commands = [('VALIGN', (0, 0), (-1, -1), 'TOP'),
                ('LINEBELOW', (0, 0), (-1, 0), 1.2, HexColor(ACCENT)),
                ('LINEBELOW', (0, 1), (-1, -1), 0.3, HexColor('#d5d8e0')),
                ('LEFTPADDING', (0, 0), (-1, -1), 5), ('RIGHTPADDING', (0, 0), (-1, -1), 5),
                ('TOPPADDING', (0, 0), (-1, -1), 4), ('BOTTOMPADDING', (0, 0), (-1, -1), 4)]
    commands += [('BACKGROUND', (0, row), (-1, row), HexColor('#f3f1fb')) for row in range(2, len(data), 2)]
    table.setStyle(TableStyle(commands))
    table.spaceBefore, table.spaceAfter = 4, 12
    return table


def _text(block, styles):
    from reportlab.platypus import ListFlowable, ListItem, Paragraph
    kind = block[0]
    if kind == 'p':
        return Paragraph(markup(block[1]), styles['body'])
    if kind == 'h':
        return Paragraph(markup(block[1]), styles['heading'])
    if kind in ('list', 'steps'):
        items = [ListItem(Paragraph(markup(text), styles['item']), leftIndent=16) for text in block[1]]
        return ListFlowable(items, bulletType='1' if kind == 'steps' else 'bullet', start=1 if kind == 'steps'
                            else None, leftIndent=16, bulletFontName=styles['body'].fontName,
                            bulletFontSize=10, spaceAfter=8)
    return _box(kind, block[1], styles)


def _side_text(block, styles):
    """Flowables eines Textblocks neben einem Bild. Listen kommen als einzelne Punkte: ImageAndFlowables
    kommt mit einer ListFlowable über mehrere Durchläufe (Inhaltsverzeichnis) nicht zurecht."""
    from reportlab.platypus import ListFlowable, Spacer
    flowable = _text(block, styles)
    if isinstance(flowable, ListFlowable):
        return list(flowable._content) + [Spacer(1, 4)]
    return [flowable]


def _pair(names, caption, styles, width, height):
    """Zwei Bilder gleich hoch nebeneinander über die ganze Breite (PC und Handy oder zwei Handys)."""
    from reportlab.platypus import KeepTogether, Paragraph, Table, TableStyle
    sizes = [(name, _size(name)) for name in names]
    sizes = [(name, size) for name, size in sizes if size is not None]
    if not sizes:
        return None
    ratio = sum(w / h for _name, (w, h) in sizes)
    row_height = min((width - GAP * (len(sizes) - 1)) / ratio, height * MAX_HEIGHT)
    pictures = [_image(name, width, row_height) for name, _size_ in sizes]
    table = Table([pictures], colWidths=[pic.drawWidth + GAP for pic in pictures])
    table.setStyle(TableStyle([('ALIGN', (0, 0), (-1, -1), 'CENTER'), ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                               ('LEFTPADDING', (0, 0), (-1, -1), 0), ('RIGHTPADDING', (0, 0), (-1, -1), 0)]))
    return KeepTogether([table, Paragraph(markup(caption), styles['caption'])])


def _portrait(block):
    size = _size(block[1]) if block[0] == 'img' else None
    return size is not None and size[1] > size[0]


def _blocks(blocks, styles, width, height):
    """Blöcke eines Kapitels als Flowables. Ein Handy-Bild (hochkant) steht rechts, die Textblöcke danach
    fließen links daneben bis zum nächsten Bild; eine Überschrift direkt davor kommt mit in die Spalte.
    Querformat-Bilder nehmen die ganze Breite."""
    from reportlab.platypus import CondPageBreak, ImageAndFlowables, KeepTogether, Paragraph
    story = []
    index = 0

    def opens_picture(at):
        """Überschrift, auf die gleich ein Bild oder eine Tabelle folgt: gehört dazu, nicht neben ein Bild davor."""
        return (blocks[at][0] == 'h' and at + 1 < len(blocks) and blocks[at + 1][0] in ('img', 'pair', 'table'))

    while index < len(blocks):
        block = blocks[index]
        kind = block[0]
        index += 1
        if kind == 'h' and index < len(blocks) and _portrait(blocks[index]):
            heading, block, kind = block, blocks[index], 'img'
            index += 1
        else:
            heading = None
        if kind in TEXT_BLOCKS:
            if kind == 'h':   # keine Überschrift allein unten auf der Seite
                story.append(CondPageBreak(HEADING_ROOM))
            story.append(_text(block, styles))
        elif kind == 'img':
            size = _size(block[1])
            if size is None:
                if heading is not None:
                    story.append(_text(heading, styles))
                continue
            caption = Paragraph(markup(block[2]), styles['caption'])
            if size[1] > size[0]:
                picture = _image(block[1], width * SIDE_WIDTH, height * MAX_HEIGHT)
                side = [_text(heading, styles)] if heading is not None else []
                while index < len(blocks) and blocks[index][0] in TEXT_BLOCKS and not opens_picture(index):
                    side += _side_text(blocks[index], styles)
                    index += 1
                if side:
                    story.append(ImageAndFlowables(_figure(picture, caption), side, imageLeftPadding=GAP,
                                                   imageRightPadding=0, imageBottomPadding=10, imageSide='right'))
                    continue
            else:
                picture = _image(block[1], width * 0.92, height * MAX_HEIGHT * 1.15)
            story.append(KeepTogether([picture, caption]))
        elif kind == 'pair':
            flowable = _pair(block[1:3], block[3], styles, width, height)
            if flowable is not None:
                story.append(flowable)
        elif kind == 'table':
            story.append(_table(block, styles, width))
        else:
            raise ValueError(f'Unbekannter Handbuch-Block: {kind}')
    return story


def build_manual(target, version=''):
    """Schreibt das Handbuch als PDF nach target und gibt den Pfad zurück."""
    from reportlab.lib.colors import HexColor
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import cm
    from reportlab.platypus import BaseDocTemplate, Frame, PageBreak, PageTemplate, Paragraph, Spacer
    from reportlab.platypus.tableofcontents import TableOfContents
    styles = _styles()
    regular, _bold = _fonts()
    margin = 1.8 * cm
    width, height = A4[0] - 2 * margin, A4[1] - 2 * margin - 0.6 * cm

    class Document(BaseDocTemplate):
        def afterFlowable(self, flowable):
            if getattr(flowable, 'style', None) is styles['chapter']:
                # Das Inhaltsverzeichnis liest den Eintrag wieder als Markup: & (D&D) muss maskiert sein.
                self.notify('TOCEntry', (0, escape(flowable.getPlainText()), self.page))

    def footer(canvas, doc):
        if doc.page == 1:
            return
        canvas.saveState()
        canvas.setFont(regular, 8)
        canvas.setFillColor(HexColor(MUTED))
        canvas.drawString(margin, 0.9 * cm, manual.TITLE + (f' · Version {version}' if version else ''))
        canvas.drawRightString(A4[0] - margin, 0.9 * cm, f'Seite {doc.page}')
        canvas.restoreState()

    doc = Document(str(target), pagesize=A4, leftMargin=margin, rightMargin=margin, topMargin=margin,
                   bottomMargin=margin + 0.6 * cm, title=manual.TITLE, author='DnD Lokal', subject=manual.SUBTITLE)
    frame = Frame(margin, margin + 0.6 * cm, width, height, id='body')
    doc.addPageTemplates([PageTemplate(id='page', frames=[frame], onPage=footer)])

    story = [Spacer(1, 3 * cm)]
    logo = image_path(manual.LOGO)
    if logo.is_file():
        from reportlab.platypus import Image
        from reportlab.lib.utils import ImageReader
        w, h = ImageReader(str(logo)).getSize()
        side = 6 * cm
        story.append(Image(str(logo), width=side, height=side * h / w))
        story.append(Spacer(1, 1 * cm))
    story.append(Paragraph(markup(manual.TITLE), styles['title']))
    story.append(Paragraph(markup(manual.SUBTITLE), styles['subtitle']))
    if version:
        story.append(Spacer(1, 0.6 * cm))
        story.append(Paragraph(markup(f'Version {version}'), styles['subtitle']))
    story.append(PageBreak())
    toc = TableOfContents()
    toc.levelStyles = [styles['toc']]
    toc.dotsMinLevel = 0
    story += [Paragraph('Inhalt', styles['toc_title']), toc]
    for number, chapter in enumerate(manual.CHAPTERS, 1):
        story.append(PageBreak())
        story.append(Paragraph(markup(f'{number}  {chapter["title"]}'), styles['chapter']))
        story += _blocks(chapter['blocks'], styles, width, height)
    from reportlab import rl_config
    ascii85, rl_config.useA85 = rl_config.useA85, 0   # Bilder binär einbetten: ein Viertel kleiner
    try:
        doc.multiBuild(story)
    finally:
        rl_config.useA85 = ascii85
    return Path(target)


def cached_manual(version=''):
    """Pfad zum Handbuch dieser Version; erzeugt es beim ersten Aufruf (im Datenordner der App)."""
    with _BUILDING:
        return _cached_manual(version)


def _cached_manual(version):
    folder = Path(user_data_dir()) / 'manual'
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / file_name(version)
    if target.is_file() and target.stat().st_size > 0:
        return target
    for old in folder.glob('DnD-Lokal-Handbuch*.pdf'):
        try:
            old.unlink()
        except OSError:
            pass
    temporary = target.with_suffix(f'.{os.getpid()}.part')
    try:
        build_manual(temporary, version)
        temporary.replace(target)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
    return target
