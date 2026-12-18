"""Build the presentation (16:9 PowerPoint, Chinese) from report/figures and results/.

    python report/make_figures.py
    python report/build_slides.py        # -> deliverables/行人偵測導向AV1影片壓縮_簡報.pptx
"""
import csv
import json
import statistics
from pathlib import Path

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
FIG = HERE / "figures"
RES = ROOT / "results"
OUT = ROOT / "deliverables" / "行人偵測導向AV1影片壓縮_簡報.pptx"

NAVY, BLUE, ORANGE, AQUA = RGBColor(0x14, 0x23, 0x3C), RGBColor(0x25, 0x7D, 0xE0), RGBColor(0xF4, 0x72, 0x30), RGBColor(0x00, 0xB8, 0x94)
INK, INK2, MUTED, TINT, WHITE = RGBColor(0x19, 0x19, 0x19), RGBColor(0x59, 0x59, 0x59), RGBColor(0x9A, 0xA8, 0xBD), RGBColor(0xEE, 0xF4, 0xFC), RGBColor(0xFF, 0xFF, 0xFF)
LATIN, EA = "Calibri", "Microsoft JhengHei"
SW, SH = 13.333, 7.5


def rows(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


boot = {(r["clip"], r["family"], r["anchor"]): r for r in rows(RES / "generalization/bootstrap.csv")}
bd = {(r["clip"], r["family"], r["anchor"]): r for r in rows(RES / "generalization/bd.csv")}
CLIPS = sorted({c for c, _, _ in boot})
vals = [float(boot[(c, "final", "base")]["bd_ap50_pp"]) for c in CLIPS]
MEAN = statistics.mean(vals)
SIG = sum(float(boot[(c, "final", "base")]["ci95_lo"]) > 0 for c in CLIPS)
RATE = sorted(float(bd[(c, "final", "base")]["bd_rate_ap50_pct"]) for c in CLIPS)[len(CLIPS) // 2]
RHO = json.loads((FIG / "meta.json").read_text())["spearman_headroom"]

prs = Presentation()
prs.slide_width, prs.slide_height = Inches(SW), Inches(SH)
BLANK = prs.slide_layouts[6]


# ------------------------------------------------------------------ helpers
def font(run, size, color=INK, bold=False, italic=False):
    run.font.size = Pt(size); run.font.bold = bold; run.font.italic = italic
    run.font.color.rgb = color; run.font.name = LATIN
    rpr = run._r.get_or_add_rPr()
    for tag in ("a:latin", "a:ea", "a:cs"):
        el = rpr.find(qn(tag))
        if el is None:
            el = rpr.makeelement(qn(tag), {}); rpr.append(el)
        el.set("typeface", EA if tag == "a:ea" else LATIN)


def text(slide, x, y, w, h, paras, size=16, color=INK, bold=False, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP,
         spacing=6, name=None):
    """paras: str or list of str / (str, dict) ; '**x**' marks bold spans; a leading '• ' makes a bullet."""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    if name: tb.name = name
    tf = tb.text_frame; tf.word_wrap = True; tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = Inches(0.02); tf.margin_top = tf.margin_bottom = Inches(0.02)
    for i, p in enumerate([paras] if isinstance(paras, str) else paras):
        opts = {}
        if isinstance(p, tuple):
            p, opts = p
        para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        para.alignment = opts.get("align", align)
        para.space_after = Pt(opts.get("spacing", spacing))
        bullet = p.startswith("• ")
        if bullet:
            p = p[2:]
            pPr = para._p.get_or_add_pPr()
            pPr.set("marL", str(Emu(Inches(0.25)))); pPr.set("indent", str(-Emu(Inches(0.25))))
            bu = pPr.makeelement(qn("a:buChar"), {"char": "•"}); pPr.append(bu)
        for j, part in enumerate(p.split("**")):
            if part:
                r = para.add_run(); r.text = part
                font(r, opts.get("size", size), opts.get("color", color), bold=(j % 2 == 1) or opts.get("bold", bold))
    return tb


def box(slide, x, y, w, h, fill=TINT, line=None, shape=MSO_SHAPE.ROUNDED_RECTANGLE, name=None):
    s = slide.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    if name: s.name = name
    s.fill.solid(); s.fill.fore_color.rgb = fill
    if line is None:
        s.line.fill.background()
    else:
        s.line.color.rgb = line; s.line.width = Pt(1.25)
    s.shadow.inherit = False
    if shape == MSO_SHAPE.ROUNDED_RECTANGLE:
        s.adjustments[0] = 0.08
    return s


def badge(slide, x, y, label, fill=BLUE, d=0.46, size=15):
    c = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(x), Inches(y), Inches(d), Inches(d))
    c.fill.solid(); c.fill.fore_color.rgb = fill; c.line.fill.background(); c.shadow.inherit = False
    tf = c.text_frame; tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]; p.alignment = PP_ALIGN.CENTER
    r = p.add_run(); r.text = label; font(r, size, WHITE, bold=True)
    return c


def picture(slide, name, x, y, w, h, align="center"):
    """Fit an image inside the box, keeping its aspect ratio."""
    iw, ih = Image.open(FIG / name).size
    scale = min(w / iw, h / ih)
    pw, ph = iw * scale, ih * scale
    px = x + (w - pw) / 2 if align == "center" else x
    pic = slide.shapes.add_picture(str(FIG / name), Inches(px), Inches(y + (h - ph) / 2), Inches(pw), Inches(ph))
    pic.name = name
    return pic


SLIDE_NO = [0]


def content(title, section=None, notes=None):
    s = prs.slides.add_slide(BLANK)
    SLIDE_NO[0] += 1
    if section:
        text(s, 0.6, 0.32, 8, 0.3, section, 12, BLUE, bold=True, name="section")
    text(s, 0.6, 0.6, 12.1, 0.8, title, 28, INK, bold=True, name="title")
    text(s, SW - 1.2, SH - 0.45, 0.7, 0.3, str(SLIDE_NO[0]), 10, MUTED, align=PP_ALIGN.RIGHT, name="page")
    if notes:
        s.notes_slide.notes_text_frame.text = notes
    return s


def dark(notes=None):
    s = prs.slides.add_slide(BLANK)
    SLIDE_NO[0] += 1
    bg = s.background.fill; bg.solid(); bg.fore_color.rgb = NAVY
    if notes:
        s.notes_slide.notes_text_frame.text = notes
    return s


def stat(slide, x, y, w, value, label, color=BLUE):
    text(slide, x, y, w, 0.9, value, 40, color, bold=True)
    text(slide, x, y + 0.85, w, 0.8, label, 13, INK2)


def takeaway(slide, x, y, w, h, title, lines, fill=TINT):
    box(slide, x, y, w, h, fill)
    text(slide, x + 0.25, y + 0.2, w - 0.5, h - 0.3, [(title, {"bold": True, "size": 15, "color": NAVY})] + lines, 14,
         INK, spacing=7)


# ------------------------------------------------------------------ 1 title
s = dark("本專題研究「為機器偵測而壓縮」：傳送端先找行人，讓 AV1 把位元留給行人，看接收端在相同碼率下能否找到更多人。"
         "簡報依研究過程展開：第一輪實作、診斷、兩個優化，最後驗證泛化。")
text(s, 0.9, 2.2, 11.5, 1.2, "行人偵測導向的低碼率 AV1 影片壓縮", 40, WHITE, bold=True)
text(s, 0.9, 3.35, 11.5, 0.6, "從 64×64 區塊 ROI 到像素級背景模糊：觀察、診斷與優化", 20, MUTED)
text(s, 0.9, 5.6, 11.5, 0.4, "視訊壓縮　期末專題　·　2026 年 12 月", 14, MUTED)
for i, c in enumerate((BLUE, ORANGE, AQUA)):
    badge(s, 0.9 + i * 0.6, 1.35, "", c, d=0.34)

# ------------------------------------------------------------------ 2 key numbers
s = content("相同碼率下，接收端找到更多行人", "重點結果",
            f"九段 MOT15 影片的平均 BD-AP50 是 {MEAN:+.2f} 個百分點，{SIG} 段的信賴區間不含 0，沒有任何一段顯著變差。"
            f"達到相同 AP50 所需碼率的中位數變化約 {RATE:.0f}%。推論只在 8.4% 的影格執行，延遲 P95 29 ms。")
cards = [(f"{MEAN:+.2f} pp", "9 段影片的平均 BD-AP50\n（相同碼率下多得的 AP50）", BLUE),
         (f"{SIG} / 9", "段影片顯著提升\n0 段顯著變差", BLUE),
         (f"{RATE:.0f}%", "達到相同 AP50 所需碼率\n（中位數）", ORANGE),
         ("8.4%", "影格需要執行 YOLO\n（每 12 幀一次）", AQUA),
         ("29 ms", "每幀處理時間 P95\n0% 超過 40 ms 幀期", AQUA)]
for i, (v, lab, col) in enumerate(cards):
    x = 0.6 + i * 2.47
    box(s, x, 1.9, 2.25, 2.6, TINT)
    text(s, x + 0.2, 2.15, 1.95, 0.9, v, 36, col, bold=True)
    text(s, x + 0.2, 3.15, 1.95, 1.2, lab.split("\n"), 13, INK2, spacing=2)
text(s, 0.6, 4.95, 12.1, 1.6, [
    "• 最終系統：**關閉 AQ ＋ 行人框外像素級背景模糊 ＋ 每 12 幀非同步 YOLO ＋ 光流補框**",
    "• 輸出仍是標準 AV1 碼流，接收端不需修改；代價是背景畫質下降，適合以機器偵測為主的應用",
    "• 64×64 區塊 ROI 在 9 段影片上都沒有顯著差異（連人工標註框當 ROI 也一樣）"], 16, spacing=8)

# ------------------------------------------------------------------ 3 problem
s = content("問題：頻寬有限時，遠處小行人最先被壓壞", "問題情境",
            "攝影機把影片壓縮後傳到遠端伺服器做行人偵測。一般編碼器把位元平均分給整個畫面；遠處行人只有幾十個像素，最先被壓壞。"
            "如果傳送端知道行人在哪裡，就有機會把位元集中過去。我們同時衡量偵測收益與傳送端成本。")
steps = [("傳送端", "攝影機影格\n＋ YOLOX-Tiny 找行人", BLUE), ("編碼", "SVT-AV1\n讓位元偏向行人", BLUE),
         ("傳輸", "低碼率\nAV1 碼流", INK2), ("接收端", "解碼 ＋ YOLOX-Tiny\n每幀偵測、計算 AP50", INK2)]
for i, (h, b, col) in enumerate(steps):
    x = 0.6 + i * 3.15
    box(s, x, 1.9, 2.75, 1.7, TINT)
    text(s, x + 0.2, 2.05, 2.35, 0.4, h, 15, col, bold=True)
    text(s, x + 0.2, 2.5, 2.35, 1.0, b.split("\n"), 15, INK, spacing=2)
    if i < 3:
        a = s.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW, Inches(x + 2.8), Inches(2.55), Inches(0.3), Inches(0.4))
        a.fill.solid(); a.fill.fore_color.rgb = MUTED; a.line.fill.background()
takeaway(s, 0.6, 4.1, 5.9, 2.6, "偵測收益", ["• 相同碼率下，接收端 AP50 是否提高？",
                                         "• 以整條碼率–AP50 曲線的 BD-AP50／BD-rate 比較",
                                         "• 15 幀區塊 bootstrap 的 95% 信賴區間"])
takeaway(s, 6.8, 4.1, 5.9, 2.6, "傳送端成本", ["• 偵測呼叫次數（推論量）",
                                          "• 每幀處理時間 P95",
                                          "• 超過 25 fps 幀期（40 ms）的影格比例"])

# ------------------------------------------------------------------ 4 research path
s = content("研究路線：每一步的觀察決定下一步", "研究路線",
            "這不是一次設計完成的系統。第一輪實作看不到收益，我們沒有直接調參數，而是先問「為什麼」，"
            "每一次的觀察都決定了下一個實驗。")
path = [("1", "偵測排程", "區塊 ROI＋三種排程", "稀疏排程夠用，\n但 ROI 無收益"),
        ("2", "碼率曲線", "CRF 36 → 63", "CRF 36／44\n沒有壓縮損失"),
        ("3", "ROI 上限", "人工框 ROI、偏移、AQ", "機制本身無效；\n關 AQ +3.8 pp"),
        ("4", "背景模糊", "框外像素級模糊", "兩段都顯著\n+0.9～2.5 pp"),
        ("5", "非同步偵測", "每 12 幀＋光流", "推論 8.4%，\n超時 0%"),
        ("6", "泛化", "9 段 MOT15", f"平均 {MEAN:+.2f} pp\n{SIG}/9 顯著")]
for i, (n, h, d, r) in enumerate(path):
    x = 0.6 + i * 2.07
    badge(s, x, 1.8, n, BLUE if i else INK2)
    text(s, x, 2.4, 1.9, 0.45, h, 17, INK, bold=True)
    text(s, x, 2.85, 1.9, 0.75, d, 13, INK2)
    box(s, x, 3.65, 1.9, 0.95, TINT)
    text(s, x + 0.12, 3.72, 1.66, 0.85, r.split("\n"), 14, NAVY, bold=True, spacing=2)
text(s, 0.6, 4.95, 12.1, 2.0, [
    "• 1 → 2：壓縮後 AP50 ≈ 未壓縮原片，懷疑操作點沒有壓縮損失",
    "• 2 → 3：低碼率區仍無收益，人工框 ROI 的行人區 PSNR 反而較低，懷疑機制本身",
    "• 3 → 4：64×64 保護區只有 18% 在行人身上，改從像素層面減少背景位元",
    "• 4 → 5：模糊需要每幀都有框，而同步逐幀偵測會超過 40 ms 幀期"], 14, INK2, spacing=6)

# ------------------------------------------------------------------ 5 first round design
s = content("第一輪：64×64 區塊 ROI ＋ 三種偵測排程", "1　偵測排程",
            "最直接的做法是用 SVT-AV1 現成的 ROI 地圖：與行人框相交的 64×64 區塊 qindex −24，其餘為 0。偵測很貴，"
            "所以第一輪的重點是「多久偵測一次」：逐幀、固定每 4 幀，以及依畫面變動挑選時機的自適應排程。")
picture(s, "fig05_roi_vs_blur.png", 0.6, 1.7, 12.1, 3.0)
for i, (h, d) in enumerate((("逐幀 ROI", "每幀都跑 YOLOX-Tiny\n179 次／179 幀"),
                            ("固定每 4 幀", "第 0、4、8… 幀偵測\n中間沿用最近的框（45 次）"),
                            ("自適應", "每 4 幀一個名額\n依畫面變動挑幀（45 次）"))):
    x = 0.6 + i * 4.1
    box(s, x, 4.95, 3.8, 1.7, TINT)
    text(s, x + 0.25, 5.1, 3.3, 0.4, h, 16, NAVY, bold=True)
    text(s, x + 0.25, 5.55, 3.3, 1.0, d.split("\n"), 14, INK2, spacing=2)
text(s, 0.6, 1.4, 12, 0.3, "左：傳送端 YOLO 框　中：64×64 保護區塊　右：（後來的）像素級背景模糊", 12, INK2)

# ------------------------------------------------------------------ 6 first round results
s = content("稀疏排程省 75% 偵測，但 ROI 對偵測沒有幫助", "1　偵測排程",
            "左圖：三種 ROI 排程在兩段影片、兩個碼率下，相對一般 AV1 的 AP50 差異全部落在 ±0.7 pp 內，和雜訊同一量級。"
            "右圖：同步偵測時，逐幀 ROI 的 P95 達 398 ms；稀疏排程降到 55–60 ms，但仍有 25% 的影格超過 40 ms。")
picture(s, "fig02_schedules.png", 0.6, 1.55, 12.1, 3.9)
takeaway(s, 0.6, 5.55, 12.1, 1.3, "結果", [
    "• 稀疏排程與逐幀 ROI 的 AP50 差 < 0.25 pp：**偵測頻率不是瓶頸**　• 所有 ROI 與一般 AV1 的差異都在 ±0.7 pp 內",
    "• 為了配對碼率，ROI 版本的行人區 PSNR 反而低 0.2–0.4 dB　• 偵測與編碼在同一執行緒，偵測那一幀就會延誤"])

# ------------------------------------------------------------------ 7 four questions
s = content("第一輪的四個觀察，引出四個問題", "1　觀察與啟發",
            "這四個觀察決定了後面所有實驗的方向：先確認比較的條件對不對，再確認機制本身能不能贏，最後才是方法與速度。")
qs = [("壓縮後 AP50 ≈ 原片", "TUD：CRF 44 的 AP50 0.874，未壓縮 0.868", "操作點真的有壓縮損失嗎？", "診斷一"),
      ("人工框 ROI 的行人區更差", "等碼率下框內 PSNR 37.41 dB，一般 AV1 37.78 dB", "區塊 ROI 機制本身能贏嗎？", "診斷二"),
      ("保護區只有 18% 在行人上", "PETS：保護 15% 畫面，行人框只佔 2.9%", "能不能做到像素級保護？", "優化一"),
      ("同步偵測讓影格超時", "稀疏排程仍有 25% 影格 > 40 ms", "偵測能不能不擋住編碼？", "優化二")]
for i, (o, e, q, where) in enumerate(qs):
    x, y = 0.6 + (i % 2) * 6.15, 1.65 + (i // 2) * 2.6
    box(s, x, y, 5.95, 2.35, TINT)
    badge(s, x + 0.25, y + 0.25, str(i + 1), BLUE)
    text(s, x + 0.9, y + 0.25, 4.8, 0.45, o, 17, INK, bold=True)
    text(s, x + 0.9, y + 0.75, 4.8, 0.5, e, 13, INK2)
    text(s, x + 0.9, y + 1.35, 4.8, 0.5, "→ " + q, 16, NAVY, bold=True)
    text(s, x + 0.9, y + 1.82, 4.8, 0.4, where, 12, BLUE, bold=True)

# ------------------------------------------------------------------ 8 rate curve
s = content("診斷一：CRF 36／44 落在曲線的平坦處", "2　碼率–偵測曲線",
            "只跑一般 AV1，把 CRF 從 36 拉到 63。TUD 從 389 kbps 降到 84 kbps 都沒有損失；PETS 從 CRF 55 開始下降，"
            "CRF 63 掉了 14.4 個百分點，主要是小行人。第一輪的兩個操作點都在平坦區，差異只是雜訊。")
picture(s, "fig03_rate_curve.png", 0.6, 1.55, 8.2, 4.9)
takeaway(s, 9.1, 1.7, 3.6, 4.7, "發現與決定", [
    "• TUD：碼率降到 1/4.6，AP50 不變",
    "• PETS：CRF 55 起下降，CRF 63 −14.4 pp，小框 AP 0.33 → 0.16",
    "• **之後改在 AP 開始下降的區間比較**（TUD 57–63、PETS 49–63）",
    "• 每種方法 6 個 CRF，用 BD-AP50＋bootstrap CI 判斷"])

# ------------------------------------------------------------------ 9 ROI ceiling
s = content("診斷二：連人工標註框，區塊 ROI 也沒有收益", "3　區塊 ROI 的上限",
            "用人工標註框當 ROI 等於完美偵測，BD-AP50 仍是 +0.00。掃描 29 組偏移，最佳也只有 +0.88 且不顯著。"
            "反而是關閉 SVT-AV1 預設的 AQ 讓 PETS 提高 3.83 個百分點。在 aq0 上再加任何區塊 ROI 都不會更好。")
picture(s, "fig04_method_ladder.png", 0.6, 1.55, 12.1, 3.75)
takeaway(s, 0.6, 5.5, 12.1, 1.35, "啟發", [
    "• 區塊 ROI 只是「告訴編碼器怎麼分配」，會被 AQ／TPL 與碼率控制抵銷，而且 64×64 太粗　→　**不調分配，直接改內容**",
    "• `--aq-mode 0` 從此成為所有設定的基準（TPL 把位元給常被參考的靜態背景）"])

# ------------------------------------------------------------------ 10 blur
s = content("優化一：像素級背景模糊，兩段影片都顯著有效", "4　背景模糊",
            "傳送端的行人框外擴 8 像素，框外做 Gaussian 模糊並以柔邊混合，碼流仍是標準 AV1。在 aq0 之上，PETS 再提高 2.48、"
            "TUD 提高 0.90 到 1.79 個百分點。TUD 的收益來自誤報減半；PETS 則是召回率和小框 AP 都提高。")
stats = [("+2.48 pp", "PETS，σ=2，vs aq0\n95% CI [+0.67, +4.49]", BLUE), ("+6.54 pp", "PETS，σ=2，vs 一般 AV1\nBD-rate −58%", BLUE),
         ("+1.79 pp", "TUD，σ=4，vs aq0\nBD-rate −28%", BLUE), ("224 → 112", "TUD 背景誤報（FP）\n召回率不變", ORANGE)]
for i, (v, lab, col) in enumerate(stats):
    x = 0.6 + i * 3.08
    box(s, x, 1.75, 2.85, 2.2, TINT)
    text(s, x + 0.2, 1.95, 2.5, 0.8, v, 32, col, bold=True)
    text(s, x + 0.2, 2.85, 2.5, 1.0, lab.split("\n"), 13, INK2, spacing=2)
text(s, 0.6, 4.3, 12.1, 2.5, [
    "• **第一個在兩段影片都顯著的方法**，在 aq0 之上再省 9–31% 碼率",
    "• PETS：召回率 0.831 → 0.853、小框 AP 0.189 → 0.295，省下的位元保住了行人細節",
    "• 區塊 ROI 的改良（重疊門檻、小框加強）在 aq0 上仍全部 ≤ 0",
    "• 下一個問題：模糊需要每一幀都有框；稀疏偵測時，框會落後於移動中的行人"], 16, spacing=9)

# ------------------------------------------------------------------ 11 propagation
s = content("優化二：每 12 幀偵測＋光流補框，框跟得上行人", "5　稀疏偵測",
            "固定偵測間隔，比較中間幀的三種補框方式。PETS 間隔 12 幀時，沿用舊框只剩 87% 的行人像素被保護，光流能維持 97%。"
            "以 AP 來看，每 12 幀加光流和每幀偵測沒有可測得的差異，推論量只有 8.4%。")
picture(s, "fig06_coverage.png", 0.6, 1.55, 8.2, 3.6)
takeaway(s, 9.1, 1.7, 3.6, 4.9, "結果（σ=2＋aq0）", [
    "• 每 12 幀＋光流 vs base aq0：PETS **+3.19**、TUD **+1.00** pp（皆顯著）",
    "• vs 每幀偵測：−0.05／+0.04 pp，**沒有差異**",
    "• 光流讓 PETS 行人區 PSNR 不下降（沿用舊框 −0.77 dB）",
    "• 推論量 **8.4%**"])
text(s, 0.6, 5.4, 8.2, 1.2, ["• 等速外推沒有幫助；TUD 行人較大、較慢，各方法差異很小",
                             "• 光流只在亮度平面批次追蹤：每次偵測找一次特徵點，之後每幀約 2 ms"], 14, INK2, spacing=6)

# ------------------------------------------------------------------ 12 latency
s = content("把偵測移到背景執行緒：超時影格 44% → 0%", "5　非同步推論",
            "同步偵測時，偵測那一幀要等 YOLO 完成才能編碼。改成背景執行緒後，編碼器從不等待，使用最新完成的框。"
            "TUD 以 25 fps 節流，每種模式 3 輪 179 幀：P95 從 89 ms 降到 29 ms，沒有任何影格超過 40 ms，AP50 不變。")
picture(s, "fig07_latency.png", 0.6, 1.55, 12.1, 3.75)
takeaway(s, 0.6, 5.5, 12.1, 1.35, "結果", [
    "• 非同步＋每 12 幀＋光流：P95 **29.0 ms**、超時 **0%**，前處理 7.7 ms（主要是模糊本身）",
    "• 各模式 AP50 差異 ±0.5 pp 內；框平均落後 7.4 幀，但光流把框帶到目前影格"])

# ------------------------------------------------------------------ 13 final pipeline
s = content("最終系統：所有改動都在編碼前，輸出標準 AV1", "最終系統",
            "這一頁用 PETS 的同一幀，逐步呈現最終系統對影像做的事：每 12 幀偵測一次，光流把框帶到目前影格，框外擴並柔化成遮罩，"
            "遮罩外模糊，再以 aq-mode 0 編碼。接收端照常解碼、偵測。在約 15 kbps 下，這一幀最終系統命中 8 人，一般 AV1 只有 3 人。")
picture(s, "fig01_pipeline.png", 0.35, 1.5, 12.65, 4.45)
for i, (h, d) in enumerate((("--aq-mode 0", "不讓 TPL 把位元給靜態背景"), ("背景模糊 σ=2", "框外擴 8 px、8 px 柔邊"),
                            ("每 12 幀非同步 YOLO", "背景執行緒，編碼不等待"), ("LK 光流補框", "批次追蹤，約 2 ms／幀"))):
    x = 0.6 + i * 3.08
    box(s, x, 5.85, 2.85, 0.95, TINT)
    text(s, x + 0.18, 5.9, 2.55, 0.4, h, 14, NAVY, bold=True)
    text(s, x + 0.18, 6.3, 2.55, 0.4, d, 12, INK2)

# ------------------------------------------------------------------ 14 generalization curves
s = content("泛化：九段 MOT15 影片、五種方法", "6　泛化驗證",
            "九段影片涵蓋 640×480 到 1080p、7 到 30 fps、靜止與移動攝影機。每段依同一規則選 CRF 階梯。"
            "藍線是最終系統，越往左上越好；綠線是區塊 ROI，幾乎和一般 AV1 重疊。TUD-Campus 是沒有收益的例子。")
picture(s, "fig08_rd_curves.png", 0.6, 1.5, 7.2, 5.6)
takeaway(s, 8.1, 1.7, 4.6, 5.1, "比較的五種方法", [
    "• **一般 AV1**（SVT 預設）",
    "• **只關 AQ**（--aq-mode 0）",
    "• **區塊 ROI**（自適應排程，−24／0）",
    "• **背景模糊**（每 4 幀偵測，σ=2，aq0）",
    "• **最終系統**（每 12 幀＋光流，σ=2，aq0）",
    ("所有方法共用同一組 6 個 CRF，以 300 次區塊 bootstrap 估計信賴區間", {"size": 13, "color": INK2})])

# ------------------------------------------------------------------ 15 forest
s = content(f"最終系統 {SIG}/9 段顯著提升，區塊 ROI 0/9", "6　泛化驗證",
            f"每段影片的 BD-AP50 與 95% 信賴區間。最終系統平均 {MEAN:+.2f} 個百分點，{SIG} 段顯著、0 段顯著變差；區塊 ROI 九段都不顯著。"
            "收益可拆成兩部分：只關 AQ 平均 +0.90，背景模糊加稀疏偵測在 aq0 之上再加 +1.92。")
picture(s, "fig09_forest.png", 0.6, 1.5, 7.4, 5.3)
takeaway(s, 8.3, 1.7, 4.4, 5.0, "九段彙整（BD-AP50）", [
    f"• 最終系統 vs 一般 AV1：**{MEAN:+.2f} pp**，{SIG}/9 顯著",
    f"• BD-rate 中位數 **{RATE:.0f}%**；PETS、Venice-2 約省 2/3 碼率",
    "• 最終系統 vs 只關 AQ：+1.92 pp，6/9 顯著",
    "• 區塊 ROI vs 一般 AV1：−0.14 pp，0/9 顯著",
    "• 人工框內 PSNR 9 段中 8 段上升"])

# ------------------------------------------------------------------ 16 headroom
s = content("收益集中在「壓縮會傷害偵測」的影片", "6　什麼時候有效",
            f"橫軸是一般 AV1 從 CRF 48 到 63 的 AP50 降幅，也就是壓縮造成的損失空間；縱軸是最終系統的收益。兩者的 Spearman 相關是 {RHO:.2f}。"
            "沒有收益的三段，壓縮本來就不是偵測的瓶頸；其中兩段連未壓縮原片的 AP50 都只有 0.63 到 0.66。")
picture(s, "fig10_headroom.png", 0.6, 1.5, 7.0, 5.2)
takeaway(s, 7.9, 1.7, 4.8, 5.0, "解讀", [
    f"• Spearman ρ = **{RHO:.2f}**：損失空間越大，收益越大",
    "• 有效：低碼率、遠處小行人、複雜背景（PETS、Venice-2、KITTI-17）",
    "• 無效：AP 曲線平坦（TUD-Campus）或偵測器本身是瓶頸（ETH-Pedcross2、ADL-Rundle-6：遮擋、密集人群）",
    "• 漏偵的行人會被模糊，是這兩段略為負向的可能原因"])

# ------------------------------------------------------------------ 17 matched frames
s = content("同樣約 15 kbps：行人保住了，背景是刻意的犧牲", "6　代價",
            "PETS 同一幀、相近碼率。一般 AV1 只找到 3 人，最終系統找到 8 人。行人區 PSNR 從 20.3 升到 22.1 dB，"
            "背景 PSNR 從 33.8 降到 27.6 dB。對人眼來說背景明顯變糊，這是為了機器偵測做的取捨。")
picture(s, "fig11_matched_frames.png", 0.6, 1.5, 12.1, 4.55)
stats = [("3 → 8 / 8", "這一幀接收端命中的行人", BLUE), ("20.3 → 22.1 dB", "行人區 PSNR", BLUE), ("33.8 → 27.6 dB", "背景 PSNR（刻意犧牲）", ORANGE)]
for i, (v, lab, col) in enumerate(stats):
    x = 0.6 + i * 4.1
    text(s, x, 6.1, 3.8, 0.5, v, 22, col, bold=True)
    text(s, x, 6.6, 3.8, 0.4, lab, 12, INK2)

# ------------------------------------------------------------------ 18 discussion
s = content("為什麼區塊 ROI 無效、背景模糊有效", "討論",
            "三個原因：粒度、和編碼器的互動，以及對偵測器的影響。另外，偵測排程的結論是：何時偵測不如偵測會不會擋住編碼重要。")
items = [("粒度", "64×64 保護區大多是背景，降 QP 的碼率成本遠大於行人區的收益；模糊只影響真正的背景像素"),
         ("和編碼器的互動", "ROI 偏移是「建議分配」，會被 AQ／TPL 與碼率控制抵銷；模糊改的是內容，任何碼率控制都會得到同樣效果"),
         ("對偵測器的影響", "模糊同時移除容易造成誤報的紋理（TUD 誤報減半），這是區塊 ROI 做不到的"),
         ("排程的啟示", "自適應排程 4 組中只贏固定間隔 1 次；真正改善延遲的是把偵測移出編碼路徑")]
for i, (h, d) in enumerate(items):
    y = 1.65 + i * 1.3
    badge(s, 0.6, y + 0.05, str(i + 1), BLUE)
    text(s, 1.3, y, 3.2, 0.5, h, 18, INK, bold=True)
    text(s, 4.4, y, 8.3, 1.1, d, 16, INK2)

# ------------------------------------------------------------------ 19 limitations
s = content("限制與風險", "討論",
            "這些限制決定了方法的適用範圍：它是為機器偵測設計的，不適合需要人看完整畫面的應用；而且只驗證了一種偵測器。")
lims = [("背景畫質下降", "不適合需要人眼檢視完整畫面的應用（例如事後鑑識）"),
        ("漏偵會被模糊", "傳送端沒偵測到的行人更難被找到；可降低模糊強度或保留低分框"),
        ("同一個偵測模型", "傳送端與接收端都是 YOLOX-Tiny；換接收端模型需重新驗證"),
        ("離線模擬", "九段的 BD 以離線方式模擬每 12 幀＋光流，未含非同步的框延遲；即時版只在 TUD 驗證"),
        ("統計與資料", "每段 71–179 幀；偏移掃描有多重比較偏差；延遲只在同一台機器內比較")]
for i, (h, d) in enumerate(lims):
    x, y = 0.6 + (i % 2) * 6.15, 1.65 + (i // 2) * 1.75
    box(s, x, y, 5.95, 1.5, TINT)
    text(s, x + 0.25, y + 0.18, 5.45, 0.45, h, 16, NAVY, bold=True)
    text(s, x + 0.25, y + 0.65, 5.45, 0.8, d, 14, INK2)

# ------------------------------------------------------------------ 20 conclusion
s = dark("結論：區塊 ROI 的問題在機制本身與測試條件，不在偵測準不準。改成像素級背景模糊、關閉 AQ，並把稀疏偵測移出編碼路徑後，"
         "九段影片中有五段顯著提升、沒有一段變差，延遲也維持在幀期內。")
text(s, 0.9, 0.8, 11.5, 0.8, "結論", 34, WHITE, bold=True)
concl = ["第一輪區塊 ROI 無收益的原因：CRF 36／44 沒有壓縮損失，而且 64×64 區塊 ROI 在等碼率下本來就無效（人工框上限 +0.00 pp）",
         "影響最大的單一參數是 --aq-mode 0；在它之上，像素級背景模糊是唯一持續有效的空間位元分配方法",
         "每 12 幀非同步偵測＋光流：推論量 8.4%、精度等同逐幀、每幀延遲 < 40 ms",
         f"九段影片平均 {MEAN:+.2f} pp、{SIG} 段顯著、0 段變差；收益集中在低碼率、遠處小行人與複雜背景"]
for i, c in enumerate(concl):
    y = 1.85 + i * 0.95
    badge(s, 0.9, y, str(i + 1), BLUE, d=0.42, size=14)
    text(s, 1.55, y - 0.02, 10.9, 0.9, c, 17, WHITE)
text(s, 0.9, 5.9, 11.5, 0.9, ["未來工作：依偵測信心調整模糊強度・不同架構的接收端偵測器・目標碼率（CBR/VBR）即時比較・更長影片的非同步延遲影響"],
     14, MUTED)

OUT.parent.mkdir(exist_ok=True)
prs.save(OUT)
print("wrote", OUT, SLIDE_NO[0], "slides")
