"""Small python-docx toolkit shared by the Chinese and English report (A4, captions, tables, TOC, landscape pages)."""
import re

from docx import Document
from docx.enum.section import WD_ORIENT, WD_SECTION
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ACCENT = RGBColor(0x1B, 0x64, 0xBE)
INK2 = RGBColor(0x59, 0x59, 0x59)
TOKEN = re.compile(r"(\*\*.+?\*\*|`.+?`)")
CENTER, LEFT = WD_ALIGN_PARAGRAPH.CENTER, WD_ALIGN_PARAGRAPH.LEFT


class Report:
    def __init__(self, lang, fig_dir):
        self.lang, self.fig_dir = lang, fig_dir
        self.font = "Microsoft JhengHei" if lang == "zh" else "Calibri"
        self.ea_font = "Microsoft JhengHei"
        self.doc = Document()
        sec = self.doc.sections[0]
        sec.page_width, sec.page_height = Cm(21), Cm(29.7)
        sec.left_margin = sec.right_margin = Cm(2.3)
        sec.top_margin = sec.bottom_margin = Cm(2.2)
        self.text_w = 21 - 4.6
        self.table_no = self.fig_no = 0
        st = self.doc.styles
        self.set_font(st["Normal"], 11 if lang == "zh" else 11)
        st["Normal"].paragraph_format.space_after = Pt(6)
        st["Normal"].paragraph_format.line_spacing = 1.35 if lang == "zh" else 1.2
        for name, size, before, after in (("Title", 22, 0, 6), ("Heading 1", 16, 18, 8), ("Heading 2", 13, 12, 6),
                                          ("Heading 3", 11.5, 10, 4)):
            s = st[name]
            self.set_font(s, size, True, ACCENT if name != "Title" else RGBColor(0x19, 0x19, 0x19))
            s.paragraph_format.space_before = Pt(before); s.paragraph_format.space_after = Pt(after)
            s.paragraph_format.keep_with_next = True
        for name in ("List Bullet", "List Number", "Caption"):
            self.set_font(st[name], 11 if name != "Caption" else 9.5)
        st["Caption"].font.color.rgb = INK2
        st["Caption"].font.italic = False
        st["Caption"].paragraph_format.space_after = Pt(10)
        for lvl in (1, 2):  # compact table of contents (Word fills these styles when it builds the TOC)
            ts = st.add_style(f"toc {lvl}", WD_STYLE_TYPE.PARAGRAPH)
            ts.base_style = st["Normal"]
            ts.paragraph_format.space_after = Pt(1); ts.paragraph_format.line_spacing = 1.0
            ts.paragraph_format.left_indent = Cm(0.6 * (lvl - 1))
            self.set_font(ts, 10, lvl == 1)
        self.page_number_footer(sec)

    # ---------------------------------------------------------------- text
    def set_font(self, style_or_run, size=None, bold=None, color=None):
        f = style_or_run.font
        f.name = self.font
        rpr = style_or_run.element.get_or_add_rPr()
        fonts = rpr.find(qn("w:rFonts"))
        if fonts is None:
            fonts = OxmlElement("w:rFonts"); rpr.append(fonts)
        for k in ("w:ascii", "w:hAnsi", "w:cs"):
            fonts.set(qn(k), self.font)
        fonts.set(qn("w:eastAsia"), self.ea_font)
        if size: f.size = Pt(size)
        if bold is not None: f.bold = bold
        if color is not None: f.color.rgb = color

    def runs(self, p, text, size=None, color=None):
        for part in TOKEN.split(text):
            if not part:
                continue
            if part.startswith("**"):
                r = p.add_run(part[2:-2]); r.bold = True
            elif part.startswith("`"):
                r = p.add_run(part[1:-1])
                self.set_font(r)
                fonts = r._element.rPr.find(qn("w:rFonts"))
                fonts.set(qn("w:ascii"), "Consolas"); fonts.set(qn("w:hAnsi"), "Consolas")
                r.font.color.rgb = RGBColor(0x8A, 0x2B, 0x0F)
            else:
                r = p.add_run(part)
            if size: r.font.size = Pt(size)
            if color is not None: r.font.color.rgb = color
        return p

    def P(self, text, style=None, align=None, size=None, color=None):
        p = self.doc.add_paragraph(style=style)
        self.runs(p, text, size, color)
        if align is not None: p.alignment = align
        return p

    def H(self, text, level):
        return self.doc.add_heading(text, level)

    def bullets(self, items, numbered=False):
        for t in items:
            self.P(t, "List Number" if numbered else "List Bullet")

    # ---------------------------------------------------------------- tables
    @staticmethod
    def shade(cell, hex_fill):
        tcpr = cell._element.get_or_add_tcPr()
        shd = OxmlElement("w:shd")
        shd.set(qn("w:val"), "clear"); shd.set(qn("w:color"), "auto"); shd.set(qn("w:fill"), hex_fill)
        tcpr.append(shd)

    @staticmethod
    def cell_margins(table, cm=0.12):
        tblpr = table._element.tblPr
        mar = OxmlElement("w:tblCellMar")
        for side in ("top", "bottom", "left", "right"):
            e = OxmlElement(f"w:{side}")
            e.set(qn("w:w"), str(int(cm * 567 if side in ("left", "right") else cm * 300)))
            e.set(qn("w:type"), "dxa"); mar.append(e)
        tblpr.append(mar)

    def caption(self, kind, text):
        if kind == "table":
            self.table_no += 1
            label = f"表 {self.table_no}　" if self.lang == "zh" else f"**Table {self.table_no}.** "
        else:
            self.fig_no += 1
            label = f"圖 {self.fig_no}　" if self.lang == "zh" else f"**Figure {self.fig_no}.** "
        return self.P(label + text, "Caption", LEFT)

    def table(self, header, data, widths, caption=None, size=9.5, bold_rows=(), align_right=(), fill=None):
        if caption:
            c = self.caption("table", caption)
            c.paragraph_format.keep_with_next = True
            c.paragraph_format.space_after = Pt(4)
        t = self.doc.add_table(rows=1, cols=len(header))
        t.style = "Table Grid"
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        self.cell_margins(t)
        for i, h in enumerate(header):
            cell = t.rows[0].cells[i]
            cell.text = ""
            self.runs(cell.paragraphs[0], f"**{h}**", size)
            self.shade(cell, "E8F0FB")
        for ri, row in enumerate(data):
            cells = t.add_row().cells
            for i, v in enumerate(row):
                cells[i].text = ""
                txt = f"**{v}**" if ri in bold_rows and v and not str(v).startswith("**") else str(v)
                self.runs(cells[i].paragraphs[0], txt, size)
                if i in align_right:
                    cells[i].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
                if fill and ri in fill:
                    self.shade(cells[i], fill[ri])
        for row in t.rows:
            trpr = row._tr.get_or_add_trPr()
            trpr.append(OxmlElement("w:cantSplit"))
            for i, w in enumerate(widths):
                row.cells[i].width = Cm(w)
                for p in row.cells[i].paragraphs:
                    p.paragraph_format.space_after = Pt(0); p.paragraph_format.line_spacing = 1.15
        # keep a short table on one page; a long one may break, but never leaves its header alone
        for row in (t.rows[:-1] if len(t.rows) <= 14 else t.rows[:3]):
            for cell in row.cells:
                for p in cell.paragraphs:
                    p.paragraph_format.keep_with_next = True
        t.rows[0]._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
        self.doc.add_paragraph().paragraph_format.space_after = Pt(2)
        return t

    def callout(self, title, lines, fill="F3F7FD", width=None):
        box = self.doc.add_table(rows=1, cols=1); box.alignment = WD_TABLE_ALIGNMENT.CENTER
        self.cell_margins(box, 0.25)
        c = box.rows[0].cells[0]; c.width = Cm(width or self.text_w); self.shade(c, fill); c.text = ""
        self.runs(c.paragraphs[0], f"**{title}**", 11)
        for ln in lines:
            p = c.add_paragraph(style="List Bullet" if ln.startswith("- ") else None)
            self.runs(p, ln[2:] if ln.startswith("- ") else ln, 10.5)
            p.paragraph_format.space_after = Pt(3)
        self.doc.add_paragraph().paragraph_format.space_after = Pt(2)

    # ---------------------------------------------------------------- figures, fields, pages
    def figure(self, name, caption, width=None):
        p = self.doc.add_paragraph(); p.alignment = CENTER
        p.paragraph_format.keep_with_next = True
        p.add_run().add_picture(str(self.fig_dir / name), width=Cm(width or self.text_w))
        self.caption("figure", caption)

    def toc(self, title):
        self.P(f"**{title}**", size=16, color=ACCENT)
        r = self.doc.add_paragraph().add_run()
        placeholder = "（在 Word 中按 F9 更新目錄）" if self.lang == "zh" else "(Press F9 in Word to update the table of contents)"
        for kind, text in (("begin", None), ("instr", 'TOC \\o "1-2" \\h \\z \\u'), ("separate", None),
                           ("text", placeholder), ("end", None)):
            if kind in ("begin", "separate", "end"):
                e = OxmlElement("w:fldChar"); e.set(qn("w:fldCharType"), kind); r._r.append(e)
            elif kind == "instr":
                e = OxmlElement("w:instrText"); e.set(qn("xml:space"), "preserve"); e.text = text; r._r.append(e)
            else:
                e = OxmlElement("w:t"); e.text = text; r._r.append(e)

    def page_number_footer(self, section):
        p = section.footer.paragraphs[0]; p.alignment = CENTER
        r = p.add_run()
        for kind, text in (("begin", None), (None, "PAGE"), ("end", None)):
            if kind:
                e = OxmlElement("w:fldChar"); e.set(qn("w:fldCharType"), kind); r._r.append(e)
            else:
                e = OxmlElement("w:instrText"); e.text = text; r._r.append(e)
        self.set_font(r, 9, color=INK2)

    def page_break(self):
        self.doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    def orientation(self, landscape):
        sec = self.doc.add_section(WD_SECTION.NEW_PAGE)
        sec.orientation = WD_ORIENT.LANDSCAPE if landscape else WD_ORIENT.PORTRAIT
        a, b = Cm(29.7), Cm(21)
        sec.page_width, sec.page_height = (a, b) if landscape else (b, a)
        if landscape:
            sec.left_margin = sec.right_margin = Cm(1.8); sec.top_margin = sec.bottom_margin = Cm(1.8)
        else:
            sec.left_margin = sec.right_margin = Cm(2.3); sec.top_margin = sec.bottom_margin = Cm(2.2)
        return sec

    def save(self, path):
        self.doc.save(path)
        print("wrote", path)
