"""The company's design language: shared values and PDF building blocks.

Every document script imports this file, so a change here or in tokens.json changes all documents.
"""
import json
import re
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from xml.sax.saxutils import escape

SKILL = Path(__file__).resolve().parent.parent
TOKENS = json.loads((SKILL / "tokens.json").read_text(encoding="utf-8"))


# Indian digit grouping in Excel: 12,34,567.50
XLSX_MONEY = r"[>=10000000]##\,##\,##\,##0.00;[>=100000]##\,##\,##0.00;#,##0.00"
XLSX_FONT = TOKENS["font"]
TITLE_SIZE = 20


def workbook():
    """A new Excel file with every cell in the company font."""
    from openpyxl import Workbook
    from openpyxl.styles import Font
    book = Workbook()
    book.properties.creator = ""
    book._named_styles["Normal"].font = Font(name=XLSX_FONT, size=11, family=2)
    book._fonts[0] = book._named_styles["Normal"].font
    return book


def xlsx_color(name):
    return TOKENS[name].lstrip("#")


def money(value):
    return Decimal(value).quantize(Decimal("0.01"), ROUND_HALF_UP)


def indian(value):
    """1234567.5 -> 12,34,567.50"""
    sign = "-" if value < 0 else ""
    whole, frac = f"{abs(money(value)):.2f}".split(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        head = re.sub(r"(?<=\d)(?=(\d\d)+$)", ",", head)
        whole = f"{head},{tail}"
    return f"{sign}{whole}.{frac}"


def words(n):
    ones = ("Zero One Two Three Four Five Six Seven Eight Nine Ten Eleven Twelve Thirteen Fourteen "
            "Fifteen Sixteen Seventeen Eighteen Nineteen").split()
    tens = "_ _ Twenty Thirty Forty Fifty Sixty Seventy Eighty Ninety".split()
    if n < 20:
        return ones[n]
    if n < 100:
        return tens[n // 10] + (f" {ones[n % 10]}" if n % 10 else "")
    for size, name in ((10**7, "Crore"), (10**5, "Lakh"), (1000, "Thousand"), (100, "Hundred")):
        if n >= size:
            rest = n % size
            return f"{words(n // size)} {name}" + (f" {words(rest)}" if rest else "")


def rupees_in_words(value):
    value = money(value)
    paise = int(value % 1 * 100)
    return f"Rupees {words(int(value))}" + (f" and {words(paise)} Paise" if paise else "") + " Only"


def pretty(iso):
    """2027-01-05 -> 05-01-2027"""
    return "-".join(reversed(iso.split("-")))


def register_fonts():
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    for family, files in (("House", "pdf_font_files"), ("HouseSymbol", "pdf_symbol_files")):
        bold = f"{family}-Bold"
        for name, file in zip((family, bold), TOKENS[files]):
            pdfmetrics.registerFont(TTFont(name, str(SKILL / "assets" / file)))
        pdfmetrics.registerFontFamily(family, normal=family, bold=bold, italic=family, boldItalic=bold)


class Page:
    """One A4 document. Add blocks in order, then save."""

    def __init__(self, profile, base):
        from reportlab.lib import colors
        from reportlab.lib.enums import TA_RIGHT
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import ParagraphStyle
        from reportlab.lib.units import mm
        from reportlab.pdfbase import pdfmetrics

        register_fonts()
        self.glyphs, self.symbols = (pdfmetrics.getFont(f).face.charToGlyph for f in ("House", "HouseSymbol"))
        self.profile, self.base, self.mm = profile, Path(base), mm
        self.size = A4
        self.margin = TOKENS["margin_mm"] * mm
        self.width = A4[0] - 2 * self.margin
        self.ink, self.accent, self.grey, self.rule = (
            colors.HexColor(TOKENS[k]) for k in ("ink", "accent", "grey", "rule"))
        size = TOKENS["body_size"]
        self.normal = ParagraphStyle("normal", fontName="House", fontSize=size, leading=size * 1.45, textColor=self.ink)
        self.right = ParagraphStyle("right", parent=self.normal, alignment=TA_RIGHT)
        self.small = ParagraphStyle("small", parent=self.normal, fontSize=size - 1.5, leading=size * 1.25, textColor=self.grey)
        self.head = ParagraphStyle("head", parent=self.normal, fontName="House-Bold", fontSize=size + 1.5, leading=size * 1.6)
        self.title_style = ParagraphStyle("title", parent=self.normal, fontName="House-Bold", fontSize=TITLE_SIZE, leading=TITLE_SIZE * 1.2)
        self.flow = []
        self.section = 0

    # Small pieces -----------------------------------------------------------
    def text(self, value, style=None):
        """Plain text to a paragraph. **double stars** make bold; line breaks are kept.

        Characters the main font lacks, such as ₹, come from the symbol font.
        """
        from reportlab.platypus import Paragraph
        value = str(value)
        borrowed = {c for c in value if ord(c) > 126 and ord(c) not in self.glyphs and not c.isspace()}
        missing = sorted(c for c in borrowed if ord(c) not in self.symbols)
        if missing:
            raise ValueError(f"the document font cannot print these characters: {' '.join(missing)}. "
                             "Write the text in English letters")
        value = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", escape(value)).replace("\n", "<br/>")
        if borrowed:
            style = style or self.normal
            parts = re.split(r"(<b>.*?</b>)", value)
            for n, part in enumerate(parts):
                font = "HouseSymbol-Bold" if n % 2 or style.fontName == "House-Bold" else "HouseSymbol"
                parts[n] = re.sub(f"[{re.escape(''.join(borrowed))}]+", rf'<font name="{font}">\g<0></font>', part)
            value = "".join(parts)
        return Paragraph(value, style or self.normal)

    def picture(self, key, width, height, align="LEFT"):
        from reportlab.platypus import Image
        if not self.profile.get(key):
            return None
        path = self.base / self.profile[key]
        if not path.exists():
            raise ValueError(f"{key} not found: {path}")
        image = Image(str(path), width=width * self.mm, height=height * self.mm, kind="proportional")
        image.hAlign = align
        return image

    def grid(self, rows, widths, style=(), **options):
        from reportlab.platypus import Table
        base = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0)]
        return Table(rows, colWidths=widths, style=base + list(style), **options)

    def space(self, height):
        from reportlab.platypus import Spacer
        self.flow.append(Spacer(1, height * self.mm))

    # Blocks -----------------------------------------------------------------
    def letterhead(self, date_text):
        """Company block. A header_image_path strip already shows the logo and contact details."""
        from reportlab.platypus import Spacer
        p = self.profile
        lines = [self.text(f"**{p['legal_name']}**"), self.text(p["address"], self.small)]
        ids = " · ".join(f"{k} {p[f]}" for k, f in (("GSTIN", "gstin"), ("PAN", "pan")) if p.get(f))
        strip = self.profile.get("header_image_path")
        contact = "" if strip else " · ".join(p[f] for f in ("email", "phone") if p.get(f))
        lines += [self.text(t, self.small) for t in (ids, contact) if t]
        logo = None if strip else self.picture("logo_path", 42, 14)
        left = [logo, Spacer(1, 2 * self.mm), *lines] if logo else lines
        self.flow.append(self.grid([[left, self.text(date_text, self.right)]], [self.width * 0.75, self.width * 0.25]))
        self.space(7)

    def title(self, title, subtitle=""):
        self.flow.append(self.text(title.upper(), self.title_style))
        if subtitle:
            self.space(1)
            self.flow.append(self.text(subtitle))
        self.space(6)

    def columns(self, left_title, left, right_title, right):
        """Two columns, black rule on the left and accent rule on the right."""
        gap = 8 * self.mm
        col = (self.width - gap) / 2
        self.flow.append(self.grid(
            [[self.text(left_title, self.head), "", self.text(right_title, self.head)],
             [[self.text(t) for t in left], "", [self.text(t) for t in right]]], [col, gap, col],
            [("LINEBELOW", (0, 0), (0, 0), 1.2, self.ink), ("LINEBELOW", (2, 0), (2, 0), 1.2, self.accent),
             ("VALIGN", (0, 0), (-1, 0), "BOTTOM"), ("TOPPADDING", (0, 1), (-1, 1), 5)]))
        self.space(6)

    def heading(self, text):
        """Section heading with its number in an accent square."""
        from reportlab.lib.enums import TA_CENTER
        from reportlab.lib.styles import ParagraphStyle
        from reportlab.platypus import CondPageBreak
        self.section += 1
        number = ParagraphStyle("number", parent=self.head, textColor="white", alignment=TA_CENTER)
        side = 6.4 * self.mm
        self.flow.append(CondPageBreak(28 * self.mm))
        self.space(2)
        self.flow.append(self.grid([[self.text(self.section, number), self.text(text.upper(), self.head)]],
                                   [side, self.width - side], [
            ("BACKGROUND", (0, 0), (0, 0), self.accent), ("LEFTPADDING", (1, 0), (1, 0), 8),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 1.5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5)]))
        self.space(2)

    def paragraph(self, text):
        self.flow.append(self.text(text))
        self.space(2)

    def items(self, values, numbered=False):
        for n, value in enumerate(values, 1):
            mark = f"{n}." if numbered else "•"
            self.flow.append(self.grid([[self.text(mark), self.text(value)]], [6 * self.mm, self.width - 6 * self.mm],
                                       [("TOPPADDING", (0, 0), (-1, -1), 1), ("BOTTOMPADDING", (0, 0), (-1, -1), 1)]))
        self.space(2)

    def table(self, titles, rows, widths, right=()):
        """widths are shares of the page; right lists the right-aligned column numbers."""
        total = sum(widths)
        side = lambda n: self.right if n in right else self.normal
        cells = [[self.text(f"**{t}**", side(n)) for n, t in enumerate(titles)]]
        cells += [[self.text(v, side(n)) for n, v in enumerate(row)] for row in rows]
        self.flow.append(self.grid(cells, [self.width * w / total for w in widths], [
            ("LINEBELOW", (0, 0), (-1, 0), 1.2, self.ink), ("LINEBELOW", (0, 1), (-1, -1), 0.4, self.rule),
            ("RIGHTPADDING", (0, 0), (-2, -1), 6)], repeatRows=1))

    def totals(self, lines, total_label, total):
        """Sums under a table, ending in a bold total on an accent rule."""
        rows = [["", self.text(k), self.text(indian(v), self.right)] for k, v in lines]
        rows.append(["", self.text(f"**{total_label}**"), self.text(f"**₹{indian(total)}**", self.right)])
        self.flow.append(self.grid(rows, [self.width * 0.52, self.width * 0.26, self.width * 0.22], [
            ("LINEABOVE", (1, -1), (-1, -1), 1.2, self.accent), ("TOPPADDING", (0, 0), (-1, -1), 2.5)]))
        self.space(2)

    def signatures(self, names, stamp_first=False):
        """One signing block for each name."""
        from reportlab.platypus import KeepTogether, Spacer
        gap = 8 * self.mm
        col = (self.width - gap) / 2
        cells = []
        for n, name in enumerate(names):
            stamp = self.picture("stamp_path", 30, 18) if stamp_first and n == 0 else None
            cells.append([self.text(f"For **{name}**"), stamp or Spacer(1, 16 * self.mm),
                          self.grid([[self.text("Name, signature and date", self.small)]], [col],
                                    [("LINEABOVE", (0, 0), (-1, 0), 0.8, self.ink)])])
        rows = [[cells[i], "", cells[i + 1] if i + 1 < len(cells) else ""] for i in range(0, len(cells), 2)]
        self.space(5)
        self.flow.append(KeepTogether(self.grid(rows, [col, gap, col])))

    def save(self, out, name, mark=""):
        from reportlab.lib import colors
        from reportlab.platypus import BaseDocTemplate, Frame, NextPageTemplate, PageTemplate

        strip = self.picture("header_image_path", self.size[0] / self.mm, 40)
        top = 14 * self.mm
        if strip:
            top += 6 * self.mm + strip.drawHeight
            self.flow = [NextPageTemplate("later"), *self.flow]

        def first(canvas, doc):
            if strip:
                strip.drawOn(canvas, 0, self.size[1] - 7 * self.mm - strip.drawHeight)
            page(canvas, doc)

        def page(canvas, doc):
            canvas.saveState()
            y = 11 * self.mm
            if self.profile.get("cin"):
                canvas.setFont("House", 6.5)
                canvas.setFillColor(self.grey)
                canvas.drawString(self.margin, y - 10, f"CIN {self.profile['cin']} · {self.profile['legal_name']} · "
                                                       f"{self.profile['address']}")
            canvas.setStrokeColor(self.rule)
            canvas.line(self.margin, y + 9, self.size[0] - self.margin, y + 9)
            canvas.setFont("House", 7)
            canvas.setFillColor(self.grey)
            canvas.drawString(self.margin, y, name)
            canvas.drawRightString(self.size[0] - self.margin, y, f"Page {doc.page}")
            if mark:
                canvas.setFont("House-Bold", 60)
                canvas.setFillColor(colors.Color(0.5, 0.5, 0.5, alpha=0.14))
                canvas.translate(self.size[0] / 2, self.size[1] / 2)
                canvas.rotate(40)
                canvas.drawCentredString(0, 0, mark)
            canvas.restoreState()

        Path(out).parent.mkdir(parents=True, exist_ok=True)
        # ReportLab pads the text area by 6 points on each side; take that off so all blocks line up.
        def template(name, top_margin, draw):
            bottom = 20 * self.mm
            frame = Frame(self.margin - 6, bottom, self.width + 12, self.size[1] - top_margin - bottom)
            return PageTemplate(name, [frame], onPage=draw)

        BaseDocTemplate(str(out), pagesize=self.size, title=name, author=self.profile["legal_name"],
                        creator=self.profile["legal_name"], subject=name, pageTemplates=[
            template("first", top, first), template("later", 14 * self.mm, page)]).build(self.flow)
