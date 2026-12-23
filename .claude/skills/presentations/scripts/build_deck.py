#!/usr/bin/env python3
"""Build a PowerPoint deck in the company standard.

    python build_deck.py deck.json out.pptx --profile company/profile.json
    python build_deck.py --layouts

Colours, sizes and margins come from the design-language skill. Text stays editable, and the logo and project name
sit on the slide layout, so they are changed once for the whole deck.
"""
import argparse
import io
import json
import sys
from pathlib import Path

from PIL import Image, ImageOps
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml import parse_xml
from pptx.oxml.ns import nsdecls, qn
from pptx.util import Mm, Pt

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "design-language" / "scripts"))
import house  # noqa: E402

T = house.TOKENS["slide"]
W, H, M, GAP = T["width_mm"], T["height_mm"], T["margin_mm"], T["gap_mm"]
FULL = W - 2 * M
TOP = M + T["title_size"] * 0.353 + 7   # first line of content under a title
FLOOR = H - T["footer_mm"]              # content stops here
MAX_PIXELS = 2200
MAX_POINTS = 6

LAYOUTS = {
    "cover": "logo, project name and subtitle from the top of the file. Needs nothing else",
    "section": "title, optional text. A numbered divider",
    "photo": "image, optional title. One picture across the slide",
    "gallery": "title, images (1 to 4, each image + caption), optional points on the right",
    "view": "title, image, optional key_plan and points on the right",
    "drawing": "title, image, optional points. The drawing is never cropped",
    "columns": "title, left and right (each heading + points)",
    "steps": "title, steps (2 to 6, each heading + text)",
    "table": "title, headings, rows, optional right (numbers of the right-aligned columns, from 0) and note",
    "statement": "text, optional note. One sentence in large type",
}


class DeckError(Exception):
    pass


def color(name):
    return RGBColor.from_string(house.TOKENS[name].lstrip("#"))


def height_of(text, size, width, bold=False):
    """Height in mm that the text needs at this width."""
    from reportlab.lib.utils import simpleSplit
    lines = simpleSplit(str(text), "House-Bold" if bold else "House", size, width / 25.4 * 72)
    return len(lines) * size * 1.25 * 25.4 / 72


class Deck:
    def __init__(self, spec, profile, base, picture_base, mark=""):
        house.register_fonts()
        self.spec, self.profile, self.base, self.pictures, self.mark = spec, profile, base, picture_base, mark
        self.prs = Presentation()
        self.prs.slide_width, self.prs.slide_height = Mm(W), Mm(H)
        self.empty_pictures = 0
        self.sections = 0
        self.prepare_layouts()

    # Set-up -----------------------------------------------------------------
    def prepare_layouts(self):
        """Keep two layouts, set theme fonts and colours, and put the footer on the content layout."""
        layouts = self.prs.slide_layouts
        self.content, self.blank = layouts.get_by_name("Title Only"), layouts.get_by_name("Blank")
        for layout in list(layouts):
            if layout not in (self.content, self.blank):
                layouts.remove(layout)
        master = self.prs.slide_master
        for holder in (master, self.content, self.blank):
            for shape in list(holder.placeholders):
                if shape.placeholder_format.type != 1:  # keep the title only
                    shape._element.getparent().remove(shape._element)
        for holder in (master, self.content):
            title = holder.placeholders[0]
            title.left, title.top, title.width, title.height = Mm(M), Mm(M - 3), Mm(FULL), Mm(TOP - M)
        style = master._element.find(qn("p:txStyles")).find(qn("p:titleStyle")).find(qn("a:lvl1pPr"))
        style.set("algn", "l")
        run = style.find(qn("a:defRPr"))
        run.set("sz", str(T["title_size"] * 100))
        run.set("b", "1")
        run.set("cap", "all")
        body = master.placeholders[0]._element.txBody.find(qn("a:bodyPr"))
        for side in ("lIns", "rIns", "tIns", "bIns"):
            body.set(side, "0")
        body.set("anchor", "t")
        self.theme(master)

        draft = self.prs.slides.add_slide(self.blank)
        self.rule(draft, M, FLOOR + 4, FULL, "rule", 0.75)
        self.brand(draft, W - M, FLOOR + 6, 9, T["footer_size"], right=True, holder=self.content)
        for shape in list(draft.shapes):
            self.content.shapes._spTree.append(shape._element)
        ids = self.prs.slides._sldIdLst
        self.prs.part.drop_rel(ids[0].rId)
        ids.remove(ids[0])

    @staticmethod
    def theme(master):
        from lxml import etree
        part = next(r.target_part for r in master.part.rels.values() if r.reltype.endswith("/theme"))
        root = etree.fromstring(part.blob)
        for font in root.iter(qn("a:latin")):
            font.set("typeface", house.TOKENS["font"])
        for tag, name in (("dk1", "ink"), ("dk2", "grey"), ("accent1", "accent"), ("accent2", "ink"), ("accent3", "grey"),
                          ("accent4", "rule")):
            slot = next(root.iter(qn(f"a:{tag}")))
            for child in list(slot):
                slot.remove(child)
            etree.SubElement(slot, qn("a:srgbClr")).set("val", house.TOKENS[name].lstrip("#"))
        part._blob = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)

    # Pieces -----------------------------------------------------------------
    def rule(self, slide, x, y, width, name, points, height=0):
        line = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Mm(x), Mm(y), Mm(x + width), Mm(y + height))
        line._element.remove(line._element.find(qn("p:style")))  # the default style adds a shadow
        line.line.color.rgb, line.line.width = color(name), Pt(points)
        return line

    def box(self, slide, x, y, width, height, fill, text, size, ink, bold=False):
        """A filled rectangle with centred text."""
        shape = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Mm(x), Mm(y), Mm(width), Mm(height))
        shape._element.remove(shape._element.find(qn("p:style")))
        shape.fill.solid()
        shape.fill.fore_color.rgb = color(fill)
        shape.line.fill.background()
        frame = shape.text_frame
        frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = 0
        frame.vertical_anchor = MSO_ANCHOR.MIDDLE
        run = frame.paragraphs[0].add_run()
        run.text = str(text)
        run.font.size, run.font.bold, run.font.color.rgb = Pt(size), bold, color(ink)
        frame.paragraphs[0].alignment = PP_ALIGN.CENTER

    def write(self, slide, x, y, width, height, paragraphs, size=None, bold=False, ink="ink", align=None, middle=False,
              bullets=False):
        """A text box. Text that does not fit is an error, because small or hidden text spoils a slide."""
        size = size or T["body_size"]
        paragraphs = [paragraphs] if isinstance(paragraphs, str) else paragraphs
        indent = size * 0.45 if bullets else 0
        spacing = size * 0.17 if len(paragraphs) > 1 else 0
        needed = sum(height_of(p, size, width - indent, bold) + spacing for p in paragraphs)
        if needed > height + 1:
            raise DeckError(f"slide {len(self.prs.slides)}: too much text, starting \"{str(paragraphs[0])[:40]}\". "
                            "Shorten it or use another slide")
        frame = slide.shapes.add_textbox(Mm(x), Mm(y), Mm(width), Mm(height)).text_frame
        frame.word_wrap = True
        frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = 0
        frame.vertical_anchor = MSO_ANCHOR.MIDDLE if middle else MSO_ANCHOR.TOP
        for n, text in enumerate(paragraphs):
            paragraph = frame.paragraphs[0] if n == 0 else frame.add_paragraph()
            run = paragraph.add_run()
            run.text = str(text)
            run.font.size, run.font.bold, run.font.color.rgb = Pt(size), bold, color(ink)
            paragraph.alignment = align
            paragraph.space_after = Mm(spacing)
            if bullets:
                props = paragraph._p.get_or_add_pPr()
                props.set("marL", str(Mm(indent)))
                props.set("indent", str(-Mm(indent)))
                props.append(parse_xml(f'<a:buChar {nsdecls("a")} char="•"/>'))
        return needed

    def points(self, slide, x, y, width, height, values):
        if len(values) > MAX_POINTS:
            raise DeckError(f"slide {len(self.prs.slides)}: {len(values)} points. Keep to {MAX_POINTS} or use another slide")
        return self.write(slide, x, y, width, height, values, bullets=True)

    def load(self, path):
        """Turn the photo upright and make it small enough to share."""
        if not path.exists():
            raise DeckError(f"picture not found: {path}")
        image = ImageOps.exif_transpose(Image.open(path))
        image.thumbnail((MAX_PIXELS, MAX_PIXELS))
        clear = image.mode in ("RGBA", "LA", "P")
        data = io.BytesIO()
        image.convert("RGBA" if clear else "RGB").save(data, "PNG" if clear else "JPEG", quality=88)
        data.seek(0)
        return data, image.size

    def picture(self, slide, name, x, y, width, height, crop=True):
        """Fill the box by cropping, or fit inside it. An empty name leaves a marked space for the picture."""
        if not name:
            self.empty_pictures += 1
            self.box(slide, x, y, width, height, "rule", "Add picture", T["body_size"], "grey")
            return
        data, (w, h) = self.load(self.pictures / name)
        shape_ratio, box_ratio = w / h, width / height
        if crop:
            image = slide.shapes.add_picture(data, Mm(x), Mm(y), Mm(width), Mm(height))
            if shape_ratio > box_ratio:
                image.crop_left = image.crop_right = (1 - box_ratio / shape_ratio) / 2
            else:
                image.crop_top = image.crop_bottom = (1 - shape_ratio / box_ratio) / 2
        else:
            fit_w, fit_h = (width, width / shape_ratio) if shape_ratio > box_ratio else (height * shape_ratio, height)
            image = slide.shapes.add_picture(data, Mm(x + (width - fit_w) / 2), Mm(y + (height - fit_h) / 2),
                                             Mm(fit_w), Mm(fit_h))
        image._element.nvPicPr.cNvPr.set("descr", Path(name).stem)

    def brand(self, slide, x, y, height, size, right=False, holder=None):
        """Logo, vertical line, project name. x is the right edge when right is set, otherwise the centre."""
        from reportlab.pdfbase.pdfmetrics import stringWidth
        project, subtitle = self.spec["project"], self.spec.get("subtitle", "")
        logo = self.profile.get("logo_path")
        gap = height * 0.3
        if logo:
            data, (w, h) = self.load(self.base / logo)
            left = height * w / h
        else:
            name = self.profile.get("trade_name") or self.profile["legal_name"]
            left = stringWidth(name, "House-Bold", size) * 0.353 + 1
        lines = [(project, "House-Bold", size)] + ([(subtitle, "House", size * 0.8)] if subtitle else [])
        text = max(stringWidth(t, f, s) for t, f, s in lines) * 0.353 * 1.04 + 1
        total = left + 2 * gap + text
        if total > FULL * 0.9:
            raise DeckError("the project name or subtitle is too long for one line")
        x = x - total if right else x - total / 2
        if logo:
            picture = slide.shapes.add_picture(data, Mm(x), Mm(y), height=Mm(height))
            if holder:  # the footer is moved to the layout, so the picture must belong to it too
                data.seek(0)
                _, rel = holder.part.get_or_add_image_part(data)
                picture._element.blipFill.find(qn("a:blip")).set(qn("r:embed"), rel)
        else:
            self.write(slide, x, y, left, height, name, size, bold=True, middle=True)
        self.rule(slide, x + left + gap, y, 0, "ink", 1.25, height)
        box = slide.shapes.add_textbox(Mm(x + left + 2 * gap), Mm(y), Mm(text), Mm(height))
        frame = box.text_frame
        frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = 0
        frame.vertical_anchor, frame.word_wrap = MSO_ANCHOR.MIDDLE, False
        for n, (value, font, points) in enumerate(lines):
            run = (frame.paragraphs[0] if n == 0 else frame.add_paragraph()).add_run()
            run.text = value
            run.font.size, run.font.bold, run.font.color.rgb = Pt(points), font == "House-Bold", color("ink")

    def slide(self, item, titled=True):
        """New content slide with its title, slide number and label."""
        slide = self.prs.slides.add_slide(self.content)
        title = item.get("title", "")
        number = len(self.prs.slides)
        if titled:
            if not title:
                raise DeckError(f"slide {number}: needs a title")
            if height_of(title.upper(), T["title_size"], FULL, True) > T["title_size"] * 0.5:
                raise DeckError(f"slide {number}: the title must fit on one line: {title}")
            slide.shapes.title.text = title
        else:
            slide.shapes.title._element.getparent().remove(slide.shapes.title._element)
        box = slide.shapes.add_textbox(Mm(M), Mm(FLOOR + 6), Mm(FULL * 0.45), Mm(9))
        frame = box.text_frame
        frame.margin_left = frame.margin_top = frame.margin_bottom = 0
        frame.vertical_anchor, frame.word_wrap = MSO_ANCHOR.MIDDLE, True
        props = f'<a:rPr lang="en-IN" sz="{T["footer_size"] * 100}"{{}}><a:solidFill><a:srgbClr val="{{}}"/></a:solidFill></a:rPr>'
        paragraph = frame.paragraphs[0]._p
        paragraph.append(parse_xml(
            f'<a:fld {nsdecls("a")} id="{{B6F15528-21DE-4FAA-801E-634DDDAF4B2B}}" type="slidenum">'
            + props.format(' b="1"', house.TOKENS["accent"].lstrip("#")) + f"<a:t>{number}</a:t></a:fld>"))
        label = item.get("label", "")
        if label:
            run = frame.paragraphs[0].add_run()
            run.text = f"    {label}"
            run.font.size, run.font.color.rgb = Pt(T["footer_size"]), color("ink")
        return slide

    def stamp(self, slide):
        if self.mark:
            box = slide.shapes.add_textbox(Mm(W - M - 50), Mm(4), Mm(50), Mm(7))
            box.text_frame.margin_right, box.text_frame.word_wrap = 0, True
            run = box.text_frame.paragraphs[0].add_run()
            run.text = self.mark
            run.font.size, run.font.bold, run.font.color.rgb = Pt(11), True, color("accent")
            box.text_frame.paragraphs[0].alignment = PP_ALIGN.RIGHT

    # Layouts ----------------------------------------------------------------
    def cover(self, item):
        slide = self.prs.slides.add_slide(self.blank)
        self.brand(slide, W / 2, H / 2 - 11, 22, T["title_size"])
        if self.spec.get("date"):
            self.write(slide, M, H - M - 6, FULL, 6, house.pretty(self.spec["date"]), T["caption_size"], ink="grey",
                       align=PP_ALIGN.CENTER)
        return slide

    def section(self, item):
        slide = self.slide(item)
        self.sections += 1
        side, y = 20, H / 2 - 18
        self.box(slide, M, y, side, side, "accent", self.sections, 30, "paper", bold=True)
        title = slide.shapes.title
        title.left, title.top, title.width, title.height = Mm(M + side + 8), Mm(y), Mm(FULL - side - 8), Mm(side)
        title.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
        if item.get("text"):
            self.write(slide, M + side + 8, y + side + 4, FULL * 0.6, 30, item["text"], ink="grey")
        return slide

    def photo(self, item):
        titled = bool(item.get("title"))
        slide = self.slide(item, titled)
        if titled:
            self.picture(slide, item["image"], M, TOP, FULL, FLOOR - TOP)
        else:
            self.picture(slide, item["image"], 0, 0, W, FLOOR)
        return slide

    def side(self, slide, item, width):
        """Key plan and points in the right-hand column."""
        x, y = W - M - width, TOP
        if "key_plan" in item:
            self.picture(slide, item["key_plan"], x, y, width, 50, crop=False)
            y += 50 + GAP
        if item.get("points"):
            self.rule(slide, x, y, width, "accent", 1.5)
            self.points(slide, x, y + 4, width, FLOOR - y - 4, item["points"])

    def gallery(self, item):
        images = item["images"]
        if not 1 <= len(images) <= 4:
            raise DeckError(f"slide {len(self.prs.slides) + 1}: a gallery holds 1 to 4 pictures, not {len(images)}")
        slide = self.slide(item)
        side = FULL * 0.27 if item.get("points") else 0
        width = FULL - (side + 2 * GAP if side else 0)
        each = (width - GAP * (len(images) - 1)) / len(images)
        captions = [i.get("caption", "") for i in images]
        room = max(height_of(c, T["caption_size"], each) for c in captions) + 3 if any(captions) else 0
        for n, image in enumerate(images):
            x = M + n * (each + GAP)
            self.picture(slide, image["image"], x, TOP, each, FLOOR - TOP - room)
            if image.get("caption"):
                self.write(slide, x, FLOOR - room + 3, each, room - 3, image["caption"], T["caption_size"])
        if side:
            self.side(slide, item, side)
        return slide

    def view(self, item, crop=True):
        slide = self.slide(item)
        side = FULL * 0.27 if item.get("points") or "key_plan" in item else 0
        self.picture(slide, item["image"], M, TOP, FULL - (side + 2 * GAP if side else 0), FLOOR - TOP, crop)
        if side:
            self.side(slide, item, side)
        return slide

    def drawing(self, item):
        return self.view(item, crop=False)

    def columns(self, item):
        slide = self.slide(item)
        each = (FULL - 4 * GAP) / 2
        for x, key, ink in ((M, "left", "ink"), (M + each + 4 * GAP, "right", "accent")):
            self.write(slide, x, TOP + 4, each, 8, item[key]["heading"], T["heading_size"], bold=True)
            self.rule(slide, x, TOP + 14, each, ink, 1.75)
            self.points(slide, x, TOP + 19, each, FLOOR - TOP - 19, item[key]["points"])
        return slide

    def steps(self, item):
        steps = item["steps"]
        if not 2 <= len(steps) <= 6:
            raise DeckError(f"slide {len(self.prs.slides) + 1}: use 2 to 6 steps, not {len(steps)}")
        slide = self.slide(item)
        across = len(steps) if len(steps) <= 3 else (len(steps) + 1) // 2
        rows = -(-len(steps) // across)
        gap, square = 3 * GAP, 12
        each = (FULL - gap * (across - 1)) / across
        height = (FLOOR - TOP) / rows
        for n, step in enumerate(steps):
            x, y = M + n % across * (each + gap), TOP + 4 + n // across * height
            self.box(slide, x, y, square, square, "accent", n + 1, 18, "paper", bold=True)
            used = self.write(slide, x, y + square + 3, each, 16, step["heading"], T["heading_size"], bold=True)
            self.write(slide, x, y + square + used + 5, each, height - square - used - 10, step.get("text", ""))
        return slide

    def table(self, item):
        slide = self.slide(item)
        rows, right = [item["headings"], *item["rows"]], set(item.get("right", []))
        if any(len(r) != len(rows[0]) for r in rows):
            raise DeckError(f"slide {len(self.prs.slides)}: every row needs {len(rows[0])} cells")
        shares = item.get("widths") or [2] + [1] * (len(rows[0]) - 1)
        widths = [FULL * s / sum(shares) for s in shares]
        note = 12 if item.get("note") else 0
        heights = [max(height_of(v, T["body_size"], w - 6, n == 0) for v, w in zip(row, widths)) + 5
                   for n, row in enumerate(rows)]
        if sum(heights) > FLOOR - TOP - note:
            raise DeckError(f"slide {len(self.prs.slides)}: the table is too long. Split it over two slides")
        frame = slide.shapes.add_table(len(rows), len(rows[0]), Mm(M), Mm(TOP + 2), Mm(FULL), Mm(sum(heights)))
        table = frame.table
        props = table._tbl.tblPr
        for name in ("firstRow", "bandRow"):
            props.set(name, "0")
        props.find(qn("a:tableStyleId")).text = "{2D5ABB26-0587-4C30-8999-92F81FD0307C}"  # no style, no grid
        for n, width in enumerate(widths):
            table.columns[n].width = Mm(width)
        for r, row in enumerate(rows):
            table.rows[r].height = Mm(heights[r])
            for c, value in enumerate(row):
                cell = table.cell(r, c)
                cell.margin_left, cell.margin_right = Mm(0 if c == 0 else 3), Mm(3 if c < len(row) - 1 else 0)
                cell.margin_top = cell.margin_bottom = Mm(2)
                cell.vertical_anchor = MSO_ANCHOR.MIDDLE
                run = cell.text_frame.paragraphs[0].add_run()
                run.text = str(value)
                run.font.size, run.font.bold, run.font.color.rgb = Pt(T["body_size"]), r == 0, color("ink")
                cell.text_frame.paragraphs[0].alignment = PP_ALIGN.RIGHT if c in right else PP_ALIGN.LEFT
                line, weight = ("ink", 1.75) if r == 0 else ("rule", 0.75)
                cell._tc.get_or_add_tcPr().insert(0, parse_xml(
                    f'<a:lnB {nsdecls("a")} w="{int(Pt(weight))}"><a:solidFill><a:srgbClr '
                    f'val="{house.TOKENS[line].lstrip("#")}"/></a:solidFill></a:lnB>'))
        if note:
            self.write(slide, M, FLOOR - 9, FULL, 9, item["note"], T["caption_size"], ink="grey")
        return slide

    def statement(self, item):
        slide = self.slide(item, titled=False)
        self.write(slide, M + 20, 40, FULL - 40, 75, item["text"], 34, bold=True, middle=True)
        if item.get("note"):
            self.write(slide, M + 20, 122, FULL - 40, 20, item["note"], ink="grey")
        return slide

    def build(self, out):
        for number, item in enumerate(self.spec["slides"], 1):
            layout = item.get("layout")
            if layout not in LAYOUTS:
                raise DeckError(f"slide {number}: unknown layout {layout}. Choose from {', '.join(LAYOUTS)}")
            try:
                self.stamp(getattr(self, layout)(item))
            except KeyError as err:
                raise DeckError(f"slide {number} ({layout}): missing {err}") from None
        info = self.prs.core_properties
        info.title, info.comments = self.spec["project"], ""
        info.author = info.last_modified_by = self.profile["legal_name"]
        out.parent.mkdir(parents=True, exist_ok=True)
        self.prs.save(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec", type=Path, nargs="?")
    ap.add_argument("out", type=Path, nargs="?")
    ap.add_argument("--profile", type=Path)
    ap.add_argument("--layouts", action="store_true", help="list the slide layouts and what each needs")
    ap.add_argument("--sample", action="store_true")
    args = ap.parse_args(argv)
    if args.layouts:
        for name, use in LAYOUTS.items():
            print(f"{name:<11}{use}")
        return
    if not (args.spec and args.out and args.profile):
        ap.error("give DECK.json, OUT.pptx and --profile")
    try:
        spec = json.loads(args.spec.read_text(encoding="utf-8"))
        profile = json.loads(args.profile.read_text(encoding="utf-8"))
        if not args.sample and "FILL-ME" in json.dumps(profile):
            raise DeckError("the company profile still has FILL-ME values; use --sample for a trial")
        if not spec.get("project") or not spec.get("slides"):
            raise DeckError("the deck needs a project name and slides")
        deck = Deck(spec, profile, args.profile.resolve().parent, args.spec.resolve().parent,
                    "SAMPLE" if args.sample else "")
        deck.build(args.out)
    except (DeckError, ValueError) as err:
        sys.exit(f"ERROR: {err}")
    print(f"{spec['project']}: {len(spec['slides'])} slides -> {args.out}")
    if deck.empty_pictures:
        print(f"PICTURES TO ADD: {deck.empty_pictures}")


if __name__ == "__main__":
    main()
