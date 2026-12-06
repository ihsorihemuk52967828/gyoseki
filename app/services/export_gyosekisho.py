# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""教育研究業績書のExcel出力。

蓄積データから様式のシートを組み立てる。公開設定（is_public）は見ない。
論理削除されていない全件が対象である（公開と出力は独立、仕様書 5.4）。

構成:
  collect_data(researcher_id) : DBから、様式に必要なデータを辞書で集める
  build_workbook(data)        : 辞書から Workbook を作る（DBに触れない。テストしやすい）
  export_to_file(...)         : 上の2つをつなぎ、.xlsx を書き出す
"""
import datetime
import math
import re
from contextvars import ContextVar

from openpyxl import Workbook
from openpyxl.cell.rich_text import CellRichText, TextBlock
from openpyxl.cell.text import InlineFont
from openpyxl.styles import Alignment, Border, Font, Side
from openpyxl.worksheet.pagebreak import Break

from app.services.era import convert_era_text

TEMPLATE_NAME = "教育研究業績書"
LEGACY_TEMPLATE_NAMES = ("和洋女子大学 教育研究業績書（別記様式第4号その2の1）",)   # 旧名称で登録済みのDBでも見つかるようにする

PRINT_FORM_LABELS = False   # 提出先の様式番号・用紙の注記を印字するか（提出先が必要とするときだけTrue）


def _form(text):
    """様式番号などの注記。既定では印字しない（行は残し、文字だけ空にする）。"""
    return text if PRINT_FORM_LABELS else ""

SHEET_NAME = "4（2-1）"
FONT_NAME = "ＭＳ 明朝"
COL_WIDTHS = {"A": 19.7, "B": 7.5, "C": 13.3, "D": 17.5, "E": 32.8}
EDITOR_ROLE = "編著"     # achievement_authors.contribution_status に入れる値
APPEND_HOKA = True        # 編著のある書籍で、本人の名前の後に「ほか」を付ける

# 様式の見出し。export_category_mappings の output_category_name で上書きできる。
# キーは「source_type:コード」。
DEFAULT_LABELS = {
    "education_activity:E01": "１　教育方法の実践例",
    "education_activity:E02": "２　作成した教科書，教材",
    "education_activity:E03": "３　教育上の能力に関する大学等の評価",
    "education_activity:E04": "４　実務の経験を有する者についての特記事項",
    "education_activity:E05": "５　その他",
    "education_activity:E06": "１　教育改善に関する研究業績",
    "education_activity:E07": "２　特色ある学生指導",
    "education_activity:E08": "３　学内における教育関係の活動状況",
    "education_activity:E09": "４　対外的教育活動",
    "education_activity:E10": "５　大学院教育への貢献",
    "achievement:BOOK": "（著書）",
    "achievement:PAPER": "（学術論文）",
    "achievement:PRESENTATION": "口頭発表・研究発表資料",
    "achievement:REPORT": "報告書",
    "achievement:PUBLICATION": "出版物",
    "achievement:OTHER": "その他",
    "achievement:PATENT": "２　特許等",
    "social_activity:public": "公的貢献（公的審議会・委員会等）",
    "social_activity:lifelong": "生涯学習支援、普及・啓発等",
    "social_activity:industry": "産学連携等（技術移転・相談、役員兼業等）",
    "social_activity:international": "国際貢献・国際交流",
    "social_activity:other": "その他（学内学会等は、この欄に記入）",
}

# 社会貢献の分類名（social_activity_categories.category_name）の先頭で振り分ける
SOCIAL_PREFIXES = [
    ("公的", "public"),
    ("生涯学習", "lifelong"),
    ("産学連携", "industry"),
    ("国際", "international"),
]


# ---------------------------------------------------------------- 日付

_FW_DIGITS = str.maketrans("０１２３４５６７８９", "0123456789")
_DAY_RE = re.compile(r"(\d+月)\s*\d+日")
_ERA = {"明治": 1867, "大正": 1911, "昭和": 1925, "平成": 1988, "令和": 2018}
_ERA_RE = re.compile(r"(明治|大正|昭和|平成|令和)\s*(元|\d+)\s*年(?:\s*(\d+)\s*月)?")
_AD_RE = re.compile(r"(\d{4})\s*年(?:\s*(\d+)\s*月)?")


# build_workbook(era=...) で切り替える。wareki または seireki。
# 画面からの同時リクエストで混ざらないよう、ContextVar にしている。
_ERA_MODE = ContextVar("era_mode", default="wareki")


def normalize_year_month(text):
    """全角数字を半角にし、「日」を除く。年号の方式は変えない。"""
    if text is None:
        return ""
    s = str(text).translate(_FW_DIGITS).strip()
    return _DAY_RE.sub(r"\1", s)


def format_year_month(text):
    """原表記を年月に整形する（年号は _ERA_MODE の方式にそろえる）。

    例: 令和８年３月31日 → 令和8年3月 ／ 印刷中 → 印刷中
    """
    return convert_era_text(normalize_year_month(text), _ERA_MODE.get())


def date_sort_key(text):
    """和暦・西暦の原表記から (西暦年, 月) を返す。読めないものは末尾に回る。"""
    s = str(text or "").translate(_FW_DIGITS)
    m = _ERA_RE.search(s)
    if m:
        year = _ERA[m.group(1)] + (1 if m.group(2) == "元" else int(m.group(2)))
        return (year, int(m.group(3) or 0))
    m = _AD_RE.search(s)
    if m:
        return (int(m.group(1)), int(m.group(2) or 0))
    m = re.search(r"\d{4}", s)  # 「2005–2007年度」など
    if m:
        return (int(m.group(0)), 0)
    return (9999, 0)


def _sorted(items):
    return sorted(
        items,
        key=lambda x: (date_sort_key(x.get("date_raw")), x.get("order", 0), x.get("id", 0)),
    )


# ---------------------------------------------------------------- 文字列

def _squash(name):
    return "".join(str(name or "").split())


def coauthor_pieces(authors, own_name):
    """共著者の行を [(文字列, 下線の有無), ...] で返す。単著なら空。

    編著（role=編著）の著者は「A・B編著」にまとめる。
    編著のある書籍では、本人の名前の後に「ほか」を付ける（APPEND_HOKA）。
    """
    if len(authors) < 2:
        return []
    own = _squash(own_name)
    units = []
    for a in authors:
        name = a["name"]
        if a.get("role") == EDITOR_ROLE:
            if units and units[-1][0] == "editors":
                units[-1][1].append(name)
            else:
                units.append(("editors", [name]))
        else:
            units.append(("author", name))
    has_editor = any(u[0] == "editors" for u in units)

    pieces = [("(共著者：", False)]
    for i, (kind, val) in enumerate(units):
        if i:
            pieces.append(("、", False))
        if kind == "editors":
            for j, n in enumerate(val):
                if j:
                    pieces.append(("・", False))
                pieces.append((n, _squash(n) == own))
            pieces.append((EDITOR_ROLE, False))
        else:
            pieces.append((val, _squash(val) == own))
            if APPEND_HOKA and has_editor and _squash(val) == own:
                pieces.append(("ほか", False))
    pieces.append((")", False))
    return pieces


def summary_pieces(item, own_name):
    """概要欄の内容。abstract、本人担当部分、共著者の行を改行でつなぐ。"""
    pieces = []
    abstract = (item.get("abstract") or "").strip()
    if abstract:
        pieces.append((abstract, False))
    contribution = (item.get("contribution") or "").strip()
    if contribution and contribution not in abstract:
        if pieces:
            pieces.append(("\n", False))
        pieces.append((contribution, False))
    co = coauthor_pieces(item.get("authors", []), own_name)
    if co:
        if pieces:
            pieces.append(("\n", False))
        pieces.extend(co)
    return pieces


def publication_text(item):
    """発行所・雑誌名等（D欄）。原記載（remarks）を優先し、無ければ項目から組み立てる。"""
    remarks = (item.get("remarks") or "").strip()
    if remarks:
        return remarks
    parts = [
        item.get("publisher"), item.get("journal_name"), item.get("conference_name"),
    ]
    parts = [p for p in parts if p]
    tail = []
    if item.get("volume"):
        tail.append(f"Vol.{item['volume']}")
    if item.get("issue"):
        tail.append(f"No.{item['issue']}")
    if item.get("pages"):
        tail.append(f"pp.{item['pages']}")
    return ",".join(parts + tail)


def title_text(item):
    title = (item.get("title") or "").strip()
    if item.get("peer_reviewed") == 1 and "査読" not in title:
        title += "（査読付）"
    return title


# ---------------------------------------------------------------- シート組み立て

_THIN = Side(style="thin")
_BORDER = Border(left=_THIN, right=_THIN, top=_THIN, bottom=_THIN)
_WIDTH = {c: w for c, w in COL_WIDTHS.items()}


def _span_width(c1, c2):
    letters = "ABCDE"
    return sum(_WIDTH[letters[i - 1]] for i in range(c1, c2 + 1))


def _units(text):
    return sum(1.0 if ord(ch) > 0x7F else 0.55 for ch in text)


def _lines(text, width, size):
    """折り返し後の行数の見積もり。列幅(文字数単位)を画素に直し、全角1字=size×4/3画素で数える。"""
    cap = max(1.0, (width * 7 + 5) / (size * 4 / 3) * 0.92)
    return sum(max(1, math.ceil(_units(p) / cap)) for p in str(text).split("\n"))


def _row_height(lines, size):
    return max(12.75, lines * size * 1.4 + 4)


def _rich(pieces, size):
    """[(文字列, 下線)] を、下線があれば CellRichText、無ければ str にする。"""
    if not any(ul for _, ul in pieces):
        return "".join(t for t, _ in pieces)
    blocks = []
    for text, ul in pieces:
        if ul:
            blocks.append(TextBlock(InlineFont(rFont=FONT_NAME, sz=size, u="single"), text))
        else:
            blocks.append(text)
    return CellRichText(*blocks)


PAGE_CAP = 735.0  # 1ページに載せる行高の合計(pt)。A4縦・倍率95%・余白0.67inch に余裕を見た値


def _sides_border(spec, col, c1, c2):
    """spec は "LRTB" の部分集合。L・R は、結合範囲の両端のセルだけに付ける。"""
    def side(on):
        return _THIN if on else Side()
    return Border(
        left=side("L" in spec and col == c1),
        right=side("R" in spec and col == c2),
        top=side("T" in spec),
        bottom=side("B" in spec),
    )


class _Writer:
    """行を順に書く。ページに収まらないときは、改ページして見出し行を繰り返す。

    使い方: w.row(高さ) → w.put(...) を必要なだけ → w.end_row()
    """

    def __init__(self, ws):
        self.ws = ws
        self.r = 1
        self.used = 0.0
        self.h = 15.0
        self.cap = PAGE_CAP
        self.close_on_break = False  # True なら、改ページの直前の行の下に罫線を引く
        self.ncols = 5
        self.header = None        # 改ページ後に繰り返す見出し行を書く関数
        self._in_header = False

    def row(self, height, *, reserve=0.0, repeat_header=True):
        """これから書く行の高さを宣言する。reserve は、直後の行まで同じページに収めたい高さ。"""
        if (not self._in_header and self.used > 0
                and self.used + height + reserve > self.cap):
            self.ws.row_breaks.append(Break(id=self.r - 1))
            if self.close_on_break:
                for col in range(1, self.ncols + 1):
                    cell = self.ws.cell(self.r - 1, col)
                    b = cell.border
                    cell.border = Border(left=b.left, right=b.right, top=b.top, bottom=_THIN)
            self.used = 0.0
            if repeat_header and self.header:
                self._in_header = True
                self.header(self)
                self._in_header = False
        self.h = height
        self.used += height

    def put(self, c1, c2, value, *, size=9, bold=False, h="left", v="top", border=True):
        ws = self.ws
        if c2 > c1:
            ws.merge_cells(start_row=self.r, start_column=c1, end_row=self.r, end_column=c2)
        for col in range(c1, c2 + 1):
            cell = ws.cell(self.r, col)
            cell.font = Font(name=FONT_NAME, size=size, bold=bold)
            cell.alignment = Alignment(horizontal=h, vertical=v, wrap_text=True)
            if border is True:
                cell.border = _BORDER
            elif border:
                cell.border = _sides_border(border, col, c1, c2)
        ws.cell(self.r, c1).value = value

    def end_row(self):
        self.ws.row_dimensions[self.r].height = self.h
        self.r += 1


def _band(w, text):
    w.header = None
    w.row(16.5, reserve=80, repeat_header=False)
    w.put(1, 5, text, h="distributed", v="center")
    w.end_row()


def _header3(w, labels=("事項", "年月日", "概要")):
    if not w._in_header:
        w.header = lambda ww, labels=labels: _header3(ww, labels)
    w.row(15, repeat_header=False)
    w.put(1, 3, labels[0], h="center", v="center")
    w.put(4, 4, labels[1], h="center", v="center")
    w.put(5, 5, labels[2], h="center", v="center")
    w.end_row()


def _header2(w, labels):
    """貢献事例(A:D)・概要(E)の見出し。"""
    if not w._in_header:
        w.header = lambda ww, labels=labels: _header2(ww, labels)
    w.row(15.75, repeat_header=False)
    w.put(1, 4, labels[0], h="center", v="center")
    w.put(5, 5, labels[1], h="center", v="center")
    w.end_row()


def _header5(w, labels, height=26.25):
    if not w._in_header:
        w.header = lambda ww, labels=labels, height=height: _header5(ww, labels, height)
    w.row(height, reserve=40, repeat_header=False)
    for i, lab in enumerate(labels, start=1):
        w.put(i, i, lab, h="center", v="center")
    w.end_row()


def _subhead(w, text, size=9):
    w.row(12.75, reserve=40)
    w.put(1, 5, text, size=size, v="center")
    w.end_row()


def _item3(w, num, title, date, summary, size=8):
    """事項(A:C)・年月日(D)・概要(E)の1行。num が None なら番号なし。"""
    label = f"{num}.{title}" if num else title
    plain = summary if isinstance(summary, str) else str(summary)
    n = max(
        _lines(label, _span_width(1, 3), size),
        _lines(date or "", _WIDTH["D"], size),
        _lines(plain, _WIDTH["E"], size),
    )
    w.row(_row_height(n, size))
    w.put(1, 3, label, size=size)
    w.put(4, 4, date or "", size=size)
    w.put(5, 5, summary, size=size)
    w.end_row()


def _blank3(w, num=None, size=8):
    _item3(w, num, "", "", "", size)


def _item5(w, num, item, own_name, size=8):
    title = f"{num}.{title_text(item)}"
    single = item.get("single")
    kind = "単著" if single == 1 else "共著" if single == 0 else ""
    date = format_year_month(item.get("date_raw"))
    pub = publication_text(item)
    pieces = summary_pieces(item, own_name)
    plain = "".join(t for t, _ in pieces)
    n = max(
        _lines(title, _WIDTH["A"], size),
        _lines(date, _WIDTH["C"], size),
        _lines(pub, _WIDTH["D"], size),
        _lines(plain, _WIDTH["E"], size),
    )
    w.row(_row_height(n, size))
    w.put(1, 1, title, size=size)
    w.put(2, 2, kind, size=size, h="center")
    w.put(3, 3, date, size=size)
    w.put(4, 4, pub, size=size)
    w.put(5, 5, _rich(pieces, size), size=size)
    w.end_row()


GRANT_BLOCKS = [
    ("kakenhi", "（科学研究費補助金等）"),
    ("joint", "（共同研究）"),
    ("commissioned", "（受託研究）"),
    ("donation", "（寄附金）"),
    ("other", "（その他）"),
]


def grant_key(grant_type):
    """research_grants.grant_type から、様式の区分を決める。"""
    t = grant_type or ""
    if "科学研究費" in t or "科研費" in t or "補助金" in t:
        return "kakenhi"
    if "共同研究" in t:
        return "joint"
    if "受託" in t:
        return "commissioned"
    if "寄附" in t or "寄付" in t:
        return "donation"
    return "other"


def _grant_role(role):
    r = (role or "").strip()
    return r[2:] if r.startswith("研究") and len(r) > 2 else r  # 研究分担者 → 分担者


def grant_organization(g):
    """交付機関・共同研究機関等。未登録なら、研究種目を入れる。"""
    parts = [g.get("organization"), g.get("collaborating")]
    text = "\n".join(p.strip() for p in parts if p and p.strip())
    return text or (g.get("grant_type") or "")


def grant_summary(g):
    """概要・成果・金額。説明、成果、課題番号、金額、共同研究者を改行でつなぐ。"""
    lines = []
    if g.get("grant_type") and grant_organization(g) != g["grant_type"]:
        lines.append(f"研究種目：{g['grant_type']}")
    for key in ("description", "results"):
        if g.get(key) and g[key].strip():
            lines.append(g[key].strip())
    if g.get("number"):
        lines.append(f"課題番号：{g['number']}")
    if g.get("amount") is not None:
        lines.append(f"{int(g['amount']):,}{g.get('unit') or '円'}")
    members = [
        f"{m['name']}（{m['role']}）" if m.get("role") else m["name"]
        for m in g.get("members", [])
    ]
    if members:
        lines.append("共同研究者：" + "、".join(members))
    return "\n".join(lines)


def _grant_row(w, num, g, size=8):
    title = f"{num}.{g['title']}" if num else ""
    role = _grant_role(g.get("role")) if num else ""
    org = grant_organization(g) if num else ""
    period = format_year_month(g.get("date_raw")) if num else ""
    summary = grant_summary(g) if num else ""
    n = max(
        _lines(title, _WIDTH["A"], size),
        _lines(role, _WIDTH["B"], size),
        _lines(org, _WIDTH["C"], size),
        _lines(period, _WIDTH["D"], size),
        _lines(summary, _WIDTH["E"], size),
    )
    w.row(_row_height(n, size))
    for col, value in enumerate((title, role, org, period, summary), start=1):
        w.put(col, col, value, size=size, h="center" if col == 2 else "left")
    w.end_row()


def _education_block(w, data, L, code, *, with_header=False):
    if with_header:
        _header3(w)
    w.row(12.75, reserve=40)
    w.put(1, 5, L[f"education_activity:{code}"], v="center")
    w.end_row()
    items = _sorted(data.get("education", {}).get(code, []))
    if not items:
        _blank3(w)
    for i, it in enumerate(items, start=1):
        _item3(w, i, it["title"], format_year_month(it.get("date_raw")), (it.get("description") or "").strip())


def _achievement_block(w, data, L, code, own_name):
    _subhead(w, L[f"achievement:{code}"])
    items = _sorted(data.get("achievements", {}).get(code, []))
    for i, it in enumerate(items, start=1):
        _item5(w, i, it, own_name)


def _social_title(w, text):
    w.header = None
    w.row(16.5, reserve=60, repeat_header=False)
    w.put(1, 5, text, v="center")
    w.end_row()


def _social_block(w, data, L, key):
    label = L[f"social_activity:{key}"]
    items = _sorted(data.get("social", {}).get(key, []))
    _social_title(w, label)
    if key == "public":
        _header3(w, ("公的審議会・委員会等の名称等", "年月日", "概要"))
        rows = [(it["title"], format_year_month(it.get("date_raw")), (it.get("description") or "").strip()) for it in items]
        for title, date, desc in rows or [("", "", "")]:
            _item3(w, None, title, date, desc, size=8)
        return
    if key == "lifelong":
        _header3(w, ("講座名講演名等", "主催者", "概要"))
        if not items:
            _blank3(w)
        for it in items:
            desc = "\n".join(p for p in [format_year_month(it.get("date_raw")), (it.get("description") or "").strip()] if p)
            _item3(w, None, it["title"], it.get("organizer") or "", desc, size=8)
        return
    # 産学連携・国際貢献・その他: 貢献事例(A:D)・概要(E)
    _header2(w, ("貢献事例", "概要"))
    for it in items or [{"title": "", "description": ""}]:
        date = format_year_month(it.get("date_raw"))
        title = it["title"] + (f"（{date}）" if date and it["title"] else "")
        desc = (it.get("description") or "").strip()
        n = max(_lines(title, _span_width(1, 4), 8), _lines(desc, _WIDTH["E"], 8))
        w.row(_row_height(n, 8))
        w.put(1, 4, title, size=8)
        w.put(5, 5, desc, size=8)
        w.end_row()


def _title_row(w, height, c1, c2, text, **kw):
    w.row(height, repeat_header=False)
    w.put(c1, c2, text, **kw)
    w.end_row()


def build_workbook(data, today=None, labels=None, era="wareki"):
    """data から様式のWorkbookを作る。data の形は collect_data() を参照。

    ページをまたぐときは、改ページ位置を自前で決め、その節の見出し行
    （事項・年月日・概要 など）を、新しいページの先頭に繰り返す。
    """
    token = _ERA_MODE.set(era)
    try:
        return _build_workbook(data, today, labels)
    finally:
        _ERA_MODE.reset(token)


def _build_workbook(data, today, labels):
    L = {**DEFAULT_LABELS, **(labels or {})}
    today = today or datetime.date.today()
    r = data["researcher"]
    own_name = r["name"]

    wb = Workbook()
    ws = wb.active
    ws.title = SHEET_NAME
    for col, width in COL_WIDTHS.items():
        ws.column_dimensions[col].width = width
    w = _Writer(ws)

    # ---- 表題
    _title_row(w, 15, 1, 5, _form("別記様式第４号（その２の１）"), size=9, border=False, v="center")
    _title_row(w, 15, 1, 5, _form("（用紙　日本産業規格Ａ４縦型）"), size=9, border=False, h="right", v="center")
    _title_row(w, 30, 1, 5, "教育研究業績書", size=14, h="distributed", v="center")
    _title_row(w, 21, 1, 5, f"　　{today.year}年 {today.month}月 {today.day}日", size=10, h="right", v="center")
    _title_row(w, 21, 1, 5, f"氏名　　{own_name.replace(' ', '　')}　　　　", size=10, h="right", v="center")
    w.row(15, repeat_header=False)
    w.put(1, 3, "研究分野", h="distributed", v="center")
    w.put(4, 5, "研究内容のキーワード", h="distributed", v="center")
    w.end_row()
    field = (r.get("field") or "").strip()
    kw = (r.get("keywords") or "").strip()
    w.row(max(34.5, _row_height(_lines(kw, _span_width(4, 5), 9), 9)), repeat_header=False)
    w.put(1, 3, field, h="center", v="center")
    w.put(4, 5, kw, v="center")
    w.end_row()

    # ---- 教育上の能力に関する事項
    _band(w, "教育上の能力に関する事項")
    _header3(w)
    for code in ("E01", "E02", "E03", "E04", "E05"):
        _education_block(w, data, L, code)

    # ---- 職務上の実績に関する事項
    _band(w, "職務上の実績に関する事項")
    _header3(w)
    w.row(12.75, reserve=40)
    w.put(1, 5, "１　資格，免許", v="center")
    w.end_row()
    quals = _sorted(data.get("qualifications", []))
    if not quals:
        _blank3(w)
    for q in quals:
        _item3(w, None, q["title"], format_year_month(q.get("date_raw")), (q.get("note") or "").strip())
    w.row(12.75, reserve=40)
    w.put(1, 5, L["achievement:PATENT"], v="center")
    w.end_row()
    patents = _sorted(data.get("achievements", {}).get("PATENT", []))
    if not patents:
        _blank3(w)
    for it in patents:
        _item3(w, None, it["title"], format_year_month(it.get("date_raw")), (it.get("abstract") or "").strip())
    for text in ("３　実務の経験を有する者についての特記事項", "４　その他"):
        w.row(12.75, reserve=40)
        w.put(1, 5, text, v="center")
        w.end_row()
        _blank3(w)

    # ---- 研究業績等に関する事項
    _band(w, "研究業績等に関する事項")
    _header5(w, ("著書，学術論文等の名称", "単著・\n共著の別", "発行又は\n発表の年月", "発行所，発表雑誌等\n又は発表学会等の名称", "概要"))
    _achievement_block(w, data, L, "BOOK", own_name)
    _achievement_block(w, data, L, "PAPER", own_name)
    _subhead(w, "（その他）")
    for code in ("PRESENTATION", "REPORT", "PUBLICATION", "OTHER"):
        _achievement_block(w, data, L, code, own_name)

    # ---- 大学独自項目
    w.header = None
    w.row(12.75, reserve=100, repeat_header=False)
    w.put(1, 5, "以下、大学独自項目", size=8, v="center")
    w.end_row()
    _band(w, "その他の教育上の能力に関する事項")
    for code in ("E06", "E07", "E08", "E09", "E10"):
        _education_block(w, data, L, code, with_header=True)

    # ---- 外部資金の実績に関する事項
    _band(w, "外　部　資　金　の　実　績　に　関　す　る　事　項")
    _header5(w, ("研究テーマ", "代表者・分担者の別", "交付機関\n共同研究機関等", "期　間", "概　要・成　果・金　額"), 34.5)
    grants = {}
    for g in _sorted(data.get("grants", [])):
        grants.setdefault(grant_key(g.get("grant_type")), []).append(g)
    for key, text in GRANT_BLOCKS:
        _subhead(w, text)
        items = grants.get(key, [])
        if not items:
            for n in (1, 2, 3):
                _grant_row(w, n, {"title": ""})
        for i, g in enumerate(items, start=1):
            _grant_row(w, i, g)

    # ---- 社会貢献等の業績に関する事項
    _band(w, "社　会　貢　献　等　の　業　績　に　関　す　る　事　項")
    for key in ("public", "lifelong", "industry", "international", "other"):
        _social_block(w, data, L, key)

    # ---- 印刷設定（手動の改ページを使うため、倍率は固定する）
    ws.print_area = f"A1:E{w.r - 1}"
    ws.page_setup.paperSize = 9
    ws.page_setup.orientation = "portrait"
    ws.page_setup.scale = 95
    ws.sheet_properties.pageSetUpPr.fitToPage = False
    ws.page_margins.left = ws.page_margins.right = 0.79
    ws.page_margins.top = ws.page_margins.bottom = 0.67
    return wb


# ---------------------------------------------------------------- DB からの収集

def _social_key(category_name):
    for prefix, key in SOCIAL_PREFIXES:
        if (category_name or "").startswith(prefix):
            return key
    return "other"


def collect_data(researcher_id):
    """DBから様式に必要なデータを集める（論理削除済みを除く全件。公開設定は見ない）。

    戻り値の形:
      researcher: {name, field, keywords}
      education: {"E01": [{id, order, title, date_raw, description}], ...}
      qualifications: [{id, order, title, date_raw, note}]
      achievements: {"BOOK": [{id, order, title, date_raw, single, peer_reviewed,
                               abstract, contribution, remarks, publisher, journal_name,
                               conference_name, volume, issue, pages,
                               authors: [{name, role}]}], ...}
      social: {"public": [{id, order, title, date_raw, organizer, description}], ...}
      grants: [{id, order, title, grant_type, role, organization, collaborating, number,
                date_raw, amount, unit, description, results, members: [{name, role}]}]
      labels: export_category_mappings による見出しの上書き
    """
    from sqlalchemy.orm import selectinload

    from app.extensions import db
    from app.models import Researcher
    from app.models.achievement import Achievement
    from app.models.education import (
        EducationActivity,
        EducationActivityCategory,
        EducationActivityCategoryLink,
    )
    from app.models.exports import ExportCategoryMapping, ExportTemplate
    from app.models.grants import ResearchGrant
    from app.models.records import Qualification
    from app.models.social import SocialActivity, SocialActivityCategory
    from app.services.publications import normalize_type

    researcher = db.session.get(Researcher, researcher_id)
    if researcher is None or researcher.deleted_at is not None:
        raise ValueError(f"研究者が見つかりません: {researcher_id}")
    own = _squash(researcher.name_ja)

    data = {
        "researcher": {
            "name": researcher.name_ja,
            "field": researcher.research_field,
            "keywords": researcher.research_keywords,
        },
        "education": {},
        "qualifications": [],
        "achievements": {},
        "social": {},
        "grants": [],
        "labels": {},
    }

    # 教育活動（分類 E01〜E10）
    rows = db.session.execute(
        db.select(EducationActivity, EducationActivityCategory.category_code)
        .join(EducationActivityCategoryLink,
              EducationActivityCategoryLink.activity_id == EducationActivity.activity_id)
        .join(EducationActivityCategory,
              EducationActivityCategory.category_id == EducationActivityCategoryLink.category_id)
        .where(EducationActivity.researcher_id == researcher_id,
               EducationActivity.deleted_at.is_(None))
    ).all()
    for a, code in rows:
        data["education"].setdefault(code, []).append({
            "id": a.activity_id, "order": a.display_order, "title": a.title,
            "date_raw": a.date_display, "description": a.description,
        })

    # 資格・免許
    for q in db.session.execute(
        db.select(Qualification).where(
            Qualification.researcher_id == researcher_id, Qualification.deleted_at.is_(None))
    ).scalars():
        data["qualifications"].append({
            "id": q.qualification_id, "order": q.display_order, "title": q.qualification_name,
            "date_raw": q.date_display, "note": q.registration_number or q.remarks,
        })

    # 業績
    achievements = db.session.execute(
        db.select(Achievement)
        .where(Achievement.researcher_id == researcher_id, Achievement.deleted_at.is_(None))
        .options(selectinload(Achievement.detail), selectinload(Achievement.authors))
    ).scalars().all()
    for a in achievements:
        d = a.detail
        authors = [
            {"name": au.author_name_display or "", "role": au.contribution_status}
            for au in a.authors
        ]
        contribution = next(
            (au.contribution for au in a.authors
             if _squash(au.author_name_display) == own and au.contribution),
            None,
        )
        item = {
            "id": a.achievement_id, "order": a.display_order, "title": a.title,
            "date_raw": a.date_display, "single": a.is_single_authored,
            "peer_reviewed": a.peer_reviewed, "abstract": a.abstract,
            "contribution": contribution, "authors": authors,
            "remarks": d.remarks if d else None,
            "publisher": d.publisher if d else None,
            "journal_name": d.journal_name if d else None,
            "conference_name": d.conference_name if d else None,
            "volume": d.volume if d else None,
            "issue": d.issue if d else None,
            "pages": d.pages if d else None,
        }
        data["achievements"].setdefault(normalize_type(a.achievement_type), []).append(item)

    # 外部資金（研究助成）
    for g in db.session.execute(
        db.select(ResearchGrant)
        .where(ResearchGrant.researcher_id == researcher_id, ResearchGrant.deleted_at.is_(None))
        .options(selectinload(ResearchGrant.members))
    ).scalars():
        data["grants"].append({
            "id": g.grant_id, "order": g.display_order, "title": g.research_title,
            "grant_type": g.grant_type, "role": g.role,
            "organization": g.granting_organization,
            "collaborating": g.collaborating_organization,
            "number": g.grant_number, "date_raw": g.date_display,
            "amount": g.amount, "unit": g.amount_unit,
            "description": g.description, "results": g.results,
            "members": [
                {"name": m.person_name, "role": m.member_role}
                for m in sorted(g.members, key=lambda m: (m.display_order, m.grant_member_id))
            ],
        })

    # 社会貢献
    for s, cname in db.session.execute(
        db.select(SocialActivity, SocialActivityCategory.category_name)
        .join(SocialActivityCategory, SocialActivityCategory.category_id == SocialActivity.category_id)
        .where(SocialActivity.researcher_id == researcher_id, SocialActivity.deleted_at.is_(None))
    ).all():
        data["social"].setdefault(_social_key(cname), []).append({
            "id": s.social_activity_id, "order": s.display_order, "title": s.title,
            "date_raw": s.date_display, "organizer": s.organizer, "description": s.description,
        })

    # 見出しの上書き（export_category_mappings）
    template = db.session.execute(
        db.select(ExportTemplate).where(
            ExportTemplate.template_name.in_((TEMPLATE_NAME, *LEGACY_TEMPLATE_NAMES)), ExportTemplate.is_active == 1)
    ).scalar_one_or_none()
    if template is not None:
        for m in db.session.execute(
            db.select(ExportCategoryMapping).where(ExportCategoryMapping.template_id == template.template_id)
        ).scalars():
            data["labels"][f"{m.source_type}:{m.source_category_code}"] = m.output_category_name
    return data


def export_to_file(researcher_id, path, today=None, era="wareki"):
    data = collect_data(researcher_id)
    wb = build_workbook(data, today=today, labels=data.get("labels"), era=era)
    wb.save(path)
    return path
