# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""履歴書（教員個人調書）のExcel出力。

学歴・職歴・学会及び社会における活動等を、1枚の年表にまとめる様式である。
公開設定（is_public）は見ない。論理削除されていない全件が対象である。
個人情報（生年月日・住所・電話・E-mail など）を含むため、ローカルのファイルにのみ書き出す。

構成:
  collect_data(researcher_id, ...) : DBから様式に必要なデータを集める
  build_workbook(data, era=...)    : 辞書から Workbook を作る（DBに触れない）
  export_to_file(...)              : 上の2つをつなぎ、.xlsx を書き出す
"""
import datetime
import re

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, Side
from openpyxl.worksheet.pagebreak import Break  # noqa: F401  (_Writer が使う)

from app.services.era import convert_era_text, date_to_text
from app.services.export_gyosekisho import (
    FONT_NAME,
    _Writer,
    _lines,
    _row_height,
    date_sort_key,
    normalize_year_month,
)

SHEET_NAME = "4（1）"
COL_WIDTHS = {"A": 13.7, "B": 7.0, "C": 11.3, "D": 5.3, "E": 6.2, "F": 9.3,
              "G": 5.3, "H": 9.0, "I": 9.0, "J": 8.7, "K": 12.7}
_W = COL_WIDTHS
PAGE_CAP = 790.0          # A4縦・倍率85%・余白0.67inch に余裕を見た1ページの行高の合計(pt)
INCLUDE_WAYO_PAGE = False   # 大学独自項目（写真・学内通称・英字氏名・連絡先・健康状態）のページを出力するか

PRINT_FORM_LABELS = False   # 提出先の様式番号・用紙の注記を印字するか（提出先が必要とするときだけTrue）


def _form(text):
    """様式番号などの注記。既定では印字しない（行は残し、文字だけ空にする）。"""
    return text if PRINT_FORM_LABELS else ""

SCALE = 85
RETIRE_WORD = "退職"        # career_records.remarks にこの語があれば、退職の行を出す
SELF_WORD = "なし"


def _span(c1, c2):
    letters = "ABCDEFGHIJK"
    return sum(_W[letters[i - 1]] for i in range(c1, c2 + 1))


# ---------------------------------------------------------------- 文字列の組み立て（DBに触れない）

def _squash_spaces(text):
    return re.sub(r"[ \u3000]+", "", text or "")


def _join(parts, sep="\u3000"):
    return sep.join(p for p in parts if p)


def education_text(rec):
    """東北大学教育学部教育心理学科　卒業 ／ …　修了（教育学修士）"""
    place = "".join(_squash_spaces(rec.get(k)) for k in ("institution", "faculty", "department", "course"))
    text = _join([place, rec.get("event_type")])
    if rec.get("degree"):
        text += f"（{rec['degree']}）"
    return text


def qualification_text(q):
    """中学校教諭一級普通免許状（国語）　昭58中一普第2068号（宮城県教育委員会）"""
    tail = (q.get("registration_number") or "") + (f"（{q['issuer']}）" if q.get("issuer") else "")
    return _join([q["name"], tail])


def split_period(text):
    """期間の原表記を (開始, 終了の注記) に分ける。

    '平成３年８月（平成５年３月31日まで）' → ('平成３年８月', '平成５年３月31日まで')
    '平成７年～平成９年'                  → ('平成７年', '平成９年まで')
    """
    t = (text or "").strip()
    m = re.match(r"^(.*?)\s*[（(](.*?まで)[）)]\s*$", t)
    if m:
        return m.group(1).strip(), m.group(2)
    m = re.match(r"^(.*?)\s*[～〜~–]\s*(.+)$", t)
    if m and m.group(2):
        end = m.group(2).strip()
        return m.group(1).strip(), ("現在に至る" if "現在" in end else end + "まで")
    return t, None


def society_text(s, ym):
    """日本教授学習心理学会　理事（令和3年3月まで） ／ …（現在に至る）"""
    kind = s.get("type")
    text = _join([s["name"], kind if kind and kind != "会員" else ""])
    if s.get("end_raw"):
        text += f"（{ym(s['end_raw'])}まで）"
    elif kind in (None, "", "会員"):
        text += "（現在に至る）"
    return text


def activity_text(a, ym):
    """社会活動・対外的教育活動。期間の終わりは、タイトルの後ろに（…まで）で付ける。"""
    start, note = split_period(a.get("date_raw"))
    text = a["title"]
    if note:
        text += "（現在に至る）" if note == "現在に至る" else f"（{ym(note)}）"
    return start, text


def career_text(c, ym, show_end):
    """九州大学　准教授　大学院人間環境学研究院（令和8年3月まで）"""
    text = _join([c["institution"], c.get("position"), c.get("department")])
    if show_end:
        text += f"（{ym(c['end_raw'])}まで）" if c.get("end_raw") else "　現在に至る"
    return text


def group_courses(career, teachings):
    """職歴に対応する担当授業科目を、学部等ごとにまとめる。

    同じ機関で、授業の期間が職歴の期間に含まれるものを、その職歴の担当とする。
    戻り値: 表示する行のリスト。学部等が1種類なら科目だけ、複数なら「学部等　科目」の行。
    """
    start = career["start_ym"]
    end = career["end_ym"] or (9999, 12)
    groups = {}
    for t in teachings:
        if t["institution"] != career["institution"]:
            continue
        if t["start_ym"] and t["start_ym"] < start:
            continue
        if t["end_ym"] and t["end_ym"] > end:
            continue
        groups.setdefault(t.get("faculty") or "", []).append(t["name"])
    lines = []
    multiple = len(groups) > 1
    for faculty, names in groups.items():
        body = "、".join(names)
        lines.append("\u3000" + (f"{faculty}\u3000{body}" if multiple and faculty else body))
    return lines


def full_age(birth, on):
    return on.year - birth.year - ((on.month, on.day) < (birth.month, birth.day))


def split_emergency(text):
    """緊急連絡先の文字列を (氏名, 電話番号) に分ける。電話番号が見つからなければ全体を氏名にする。"""
    t = (text or "").strip()
    m = re.search(r"[0-9０-９]{2,5}[-－ー−][0-9０-９]{1,4}[-－ー−][0-9０-９]{3,4}", t)
    if not m:
        return t, ""
    name = (t[:m.start()] + t[m.end():]).strip(" 　,、（）()")
    return name, m.group(0)


# ---------------------------------------------------------------- シート組み立て

_THIN = Side(style="thin")
_BORDER = Border(left=_THIN, right=_THIN, top=_THIN, bottom=_THIN)


def _cells(w, c1, c2, value="", **kw):
    """c1〜c2 を、結合せずに1セルずつ書く（後で縦横に結合するため）。"""
    for c in range(c1, c2 + 1):
        w.put(c, c, value if c == c1 else "", **kw)


def _merge(w, r1, c1, r2, c2):
    w.ws.merge_cells(start_row=r1, start_column=c1, end_row=r2, end_column=c2)


def _band(w, text, size=9):
    w.header = None
    w.row(16.5, reserve=60, repeat_header=False)
    w.put(1, 11, text, size=size, h="distributed", v="center", border="LRTB")
    w.end_row()


def _table_header(w):
    def write(ww):
        ww.row(15, repeat_header=False)
        ww.put(1, 1, "年月", h="center", v="center", border="LRTB")
        ww.put(2, 11, "事項", h="center", v="center", border="LRTB")
        ww.end_row()
    write(w)
    w.header = write


def _entry(w, date, text, size=9):
    n = _lines(text, _span(2, 11), size)
    w.row(_row_height(n, size))
    w.put(1, 1, date or "", size=size, h="right", border="LR")
    w.put(2, 11, text, size=size, border="LR")
    w.end_row()


def _course_rows(w, lines):
    if not lines:
        return
    w.row(13.5)
    w.put(1, 1, "", border="LR")
    w.put(2, 11, "\u3000" * 4 + "担当授業科目", border="LR")
    w.end_row()
    for line in lines:
        n = _lines(line, _span(2, 11) - 6, 9)
        w.row(_row_height(n, 9))
        w.put(1, 1, "", border="LR")
        w.put(2, 11, "\u3000" * 4 + line, border="LR")
        w.end_row()


def _work_status(w, label, rows):
    """現在の職務の状況・開設後の職務の状況（勤務先・職名・所属・勤務状況）。"""
    w.header = None
    w.row(15, reserve=60, repeat_header=False)
    w.put(1, 11, label, h="center", v="center")
    w.end_row()
    w.row(15, repeat_header=False)
    w.put(1, 1, "勤務先", h="center", v="center")
    w.put(2, 2, "職名", h="center", v="center")
    w.put(3, 5, "学部等又は所属部局の名称", h="center", v="center")
    w.put(6, 11, "勤務状況", h="center", v="center")
    w.end_row()
    if not rows:
        rows = [{"place": "\u3000" + SELF_WORD + "\u3000", "position": "", "dept": "", "work": ""}]
    for r in rows:
        n = max(_lines(r["work"], _span(6, 11), 9), _lines(r["dept"], _span(3, 5), 9),
                _lines(r["place"], _W["A"], 9))
        w.row(max(21, _row_height(n, 9)))
        w.put(1, 1, r["place"], h="distributed" if r["place"].startswith("\u3000") else "left", v="center")
        w.put(2, 2, r["position"], h="center", v="center")
        w.put(3, 5, r["dept"], h="center", v="center")
        w.put(6, 11, r["work"], v="center")
        w.end_row()


def build_workbook(data, today=None, era="seireki"):
    """data から様式のWorkbookを作る。data の形は collect_data() を参照。"""
    today = today or datetime.date.today()
    p = data["person"]

    def ym(text):
        return convert_era_text(normalize_year_month(text), era)

    def full_date(d):  # 生年月日・作成日: 2026年 11月 26日
        return date_to_text(d, era, "ymd").replace("年", "年 ").replace("月", "月 ")

    wb = Workbook()
    ws = wb.active
    ws.title = SHEET_NAME
    for col, width in COL_WIDTHS.items():
        ws.column_dimensions[col].width = width
    w = _Writer(ws)
    w.cap = PAGE_CAP
    w.close_on_break = True
    w.ncols = 11

    # ---- 表題
    for text, size, h, height, bold_font in (
        (_form("別記様式第４号（その１）"), 9, "left", 15, True),
        (_form("（用紙　日本産業規格Ａ４縦型）"), 9, "right", 15, False),
        ("\u3000教員個人調書\u3000", 14, "distributed", 30, True),
        ("", 9, "left", 8, False),
    ):
        w.row(height, repeat_header=False)
        w.put(1, 11, text, size=size, h=h, v="center", border=False)
        w.end_row()
    w.row(24, repeat_header=False)
    w.put(1, 11, "\u3000履歴書\u3000", size=12, h="distributed", v="center")
    w.end_row()

    # ---- 氏名・生年月日など
    name = (p.get("name") or "").replace(" ", "\u3000")
    kana = (p.get("kana") or "").replace(" ", "\u3000")
    birth = p.get("birth_date")
    birth_text = ""
    if birth:
        birth_text = f"\u3000{full_date(birth)}\u3000（満{full_age(birth, today)}歳）"
    nationality = (p.get("nationality") or "").strip()
    if nationality in ("日本", "日本国", "Japan"):
        nationality = ""   # 記入要領(3): 外国籍の場合のみ国名を記入する

    r0 = w.r
    w.row(13.5, repeat_header=False)
    w.put(1, 1, "フリガナ", size=6, h="distributed", v="center")
    w.put(2, 3, kana, size=6, h="center", v="center")
    w.put(4, 4, "性別", h="center", v="center")
    w.put(5, 5, p.get("gender") or "", h="center", v="center")
    w.put(6, 7, "生年月日（年齢）", h="center", v="center")
    _cells(w, 8, 11, "")
    ws.cell(r0, 8).value = birth_text
    ws.cell(r0, 8).alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
    w.end_row()
    w.row(24, repeat_header=False)
    w.put(1, 1, "氏名", h="distributed", v="center")
    w.put(2, 3, name, size=11, h="center", v="center")
    _cells(w, 4, 11, "")
    w.end_row()
    for c1, c2 in ((4, 4), (5, 5), (8, 11)):
        _merge(w, r0, c1, r0 + 1, c2)
    _merge(w, r0, 6, r0 + 1, 7)

    r1 = w.r
    w.row(22.5, repeat_header=False)
    w.put(1, 1, "国籍", h="distributed", v="center")
    w.put(2, 4, nationality, h="center", v="center")
    w.put(5, 5, "現住所", h="center", v="center")
    _cells(w, 6, 11, "")
    ws.cell(r1, 7).value = p.get("address") or ""
    w.end_row()
    w.row(22.5, repeat_header=False)
    w.put(1, 1, "月額基本給", h="distributed", v="center")
    w.put(2, 3, "")
    w.put(4, 4, "千円", v="bottom")
    _cells(w, 5, 11, "")
    w.end_row()
    _merge(w, r1, 5, r1 + 1, 6)
    _merge(w, r1, 7, r1 + 1, 11)
    ws.cell(r1, 7).alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)

    # ---- 学歴（資格・免許を含む）
    _band(w, "\u3000学歴\u3000")
    _table_header(w)
    rows = [(r.get("date_raw"), education_text(r), 0, r.get("order", 0)) for r in data.get("education", [])]
    rows += [(q.get("date_raw"), qualification_text(q), 1, q.get("order", 0)) for q in data.get("qualifications", [])]
    rows.sort(key=lambda x: (date_sort_key(x[0]), x[2], x[3]))
    for date, text, _, _ in rows:
        _entry(w, ym(date), text)

    # ---- 職歴
    _band(w, "\u3000職歴\u3000")
    _table_header(w)
    careers = data.get("careers", [])
    for i, c in enumerate(careers):
        nxt = careers[i + 1] if i + 1 < len(careers) else None
        retired = RETIRE_WORD in (c.get("remarks") or "")
        show_end = (nxt is None or nxt["institution"] != c["institution"]) and not (nxt is None and not c.get("end_raw") and False)
        if retired:
            show_end = True
        _entry(w, ym(c["start_raw"]), career_text(c, ym, show_end and bool(c.get("end_raw") or nxt is None)))
        _course_rows(w, group_courses(c, data.get("teachings", [])))
        if retired and c.get("end_raw"):
            _entry(w, ym(c["end_raw"]), _join([c["institution"], c["remarks"].strip()]))

    # ---- 学会及び社会における活動等
    _band(w, "\u3000学会及び社会における活動等\u3000")
    current = []
    for s in data.get("societies", []):
        if not s.get("end_raw") and s["name"] not in current:
            current.append(s["name"])
    w.row(_row_height(_lines("".join("・" + n for n in current), _span(3, 11), 9), 9), reserve=60, repeat_header=False)
    w.put(1, 2, "現在所属している学会", h="center", v="center")
    w.put(3, 11, "".join("・" + n for n in current), v="center")
    w.end_row()
    _table_header(w)
    items = []
    for s in data.get("societies", []):
        items.append((s.get("start_raw"), society_text(s, ym), s.get("order", 0)))
    for a in data.get("activities", []):
        start, text = activity_text(a, ym)
        items.append((start, text, a.get("order", 0)))
    items.sort(key=lambda x: (date_sort_key(x[0]), x[2]))
    for date, text, _ in items:
        _entry(w, ym(date), text)

    # ---- 賞罰
    _band(w, "\u3000賞罰\u3000")
    _table_header(w)
    awards = sorted(data.get("awards", []), key=lambda a: date_sort_key(a.get("date_raw")))
    if awards:
        for a in awards:
            _entry(w, ym(a.get("date_raw")), a["title"])
    else:
        _entry(w, "", "\u3000" + SELF_WORD + "\u3000")

    # ---- 職務の状況
    w.header = None
    w.row(15, reserve=100, repeat_header=False)
    w.put(1, 11, "現\u3000\u3000在\u3000\u3000の\u3000\u3000職\u3000\u3000務\u3000\u3000の\u3000\u3000状\u3000\u3000況",
          h="center", v="center")
    w.end_row()
    w.row(15, repeat_header=False)
    w.put(1, 1, "勤務先", h="center", v="center")
    w.put(2, 2, "職名", h="center", v="center")
    w.put(3, 5, "学部等又は所属部局の名称", h="center", v="center")
    w.put(6, 11, "勤務状況", h="center", v="center")
    w.end_row()
    now = []
    for c in careers:
        if not c.get("end_raw"):
            courses = "、".join(t["name"] for t in data.get("teachings", [])
                               if t["institution"] == c["institution"] and not t.get("end_ym"))
            now.append({"place": c["institution"], "position": c.get("position") or "",
                        "dept": c.get("department") or "", "work": courses})
    for r in now or [{"place": "\u3000" + SELF_WORD + "\u3000", "position": "", "dept": "", "work": ""}]:
        w.row(24)
        w.put(1, 1, r["place"], h="distributed" if not now else "left", v="center")
        w.put(2, 2, r["position"], h="center", v="center")
        w.put(3, 5, r["dept"], h="center", v="center")
        w.put(6, 11, r["work"], v="center")
        w.end_row()
    _work_status(w, "開\u3000\u3000設\u3000\u3000後\u3000\u3000の\u3000\u3000職\u3000\u3000務\u3000\u3000の\u3000\u3000状\u3000\u3000況", [])

    # ---- 署名
    w.header = None
    w.row(24, reserve=60, repeat_header=False)
    w.put(1, 11, "\u3000上記のとおり相違ありません。", size=11, h="right", v="center", border="LRT")
    w.end_row()
    w.row(21, repeat_header=False)
    w.put(1, 11, "\u3000" * 5 + full_date(today).replace(" ", "\u3000"), size=10, v="center", border="LR")
    w.end_row()
    w.row(24, repeat_header=False)
    w.put(1, 11, f"氏名\u3000\u3000{name}\u3000\u3000\u3000\u3000\u3000\u3000", size=10, h="right", v="center", border="LRB")
    w.end_row()

    # ---- 大学独自項目
    if INCLUDE_WAYO_PAGE:
        w.row(30, reserve=250, repeat_header=False)
        w.put(1, 11, "以下、大学独自項目", size=14, h="center", v="center", border=False)
        w.end_row()
        p0 = w.r
        for i in range(6):
            w.row(14, repeat_header=False)
            w.put(1, 9, "※写真は学内での昇格、任期の審査の場合不要" if i == 5 else "", size=8,
                  h="right", v="bottom", border=False)
            _cells(w, 10, 11, "")
            w.end_row()
        _merge(w, p0, 10, p0 + 5, 11)
        ws.cell(p0, 10).value = "写真"
        ws.cell(p0, 10).alignment = Alignment(horizontal="center", vertical="center")

        r2 = w.r
        w.row(13.5, repeat_header=False)
        w.put(1, 1, "フリガナ", size=6, h="distributed", v="center")
        w.put(2, 5, p.get("nickname_kana") or "", size=6, h="center", v="center")
        w.put(6, 11, "＊学内で使用する氏名は学内通称を優先します", h="distributed", v="center")
        w.end_row()
        w.row(24, repeat_header=False)
        w.put(1, 1, "学内通称\n(ある場合)", size=8, h="distributed", v="center")
        w.put(2, 5, p.get("nickname") or "", size=11, h="center", v="center")
        w.put(6, 11, "")
        w.end_row()
        w.row(18.75, repeat_header=False)
        w.put(1, 1, "英字氏名", h="distributed", v="center")
        _cells(w, 2, 4, p.get("name_en") or "", h="center", v="center")
        w.put(5, 11, "＊国籍が日本以外の方はパスポートに記載の英字氏名を記入してください", size=8, v="center")
        w.end_row()
        w.row(18.75, repeat_header=False)
        w.put(1, 1, "")
        _cells(w, 2, 4, "")
        w.put(5, 11, "＊国籍が日本以外の場合、学内ではカタカナ氏名を使用します", size=8, v="center")
        w.end_row()
        _merge(w, w.r - 2, 1, w.r - 1, 1)
        _merge(w, w.r - 2, 2, w.r - 1, 4)

        r3 = w.r
        w.row(18.75, repeat_header=False)
        w.put(1, 1, "電話番号", h="distributed", v="center")
        w.put(2, 2, "自宅", size=8, h="center", v="center")
        w.put(3, 4, p.get("phone_home") or "", h="center", v="center")
        _cells(w, 5, 6, "E-mail", h="center", v="center")
        _cells(w, 7, 11, p.get("email") or "", h="center", v="center")
        w.end_row()
        w.row(18.75, repeat_header=False)
        w.put(1, 1, "")
        w.put(2, 2, "携帯", size=8, h="center", v="center")
        w.put(3, 4, p.get("phone_mobile") or "", h="center", v="center")
        _cells(w, 5, 11, "")
        w.end_row()
        _merge(w, r3, 1, r3 + 1, 1)
        _merge(w, r3, 5, r3 + 1, 6)
        _merge(w, r3, 7, r3 + 1, 11)

        w.row(21, repeat_header=False)
        w.put(1, 1, "健康状態", h="distributed", v="center")
        w.put(2, 11, p.get("health") or "", h="center", v="center")
        w.end_row()

        ename, ephone = split_emergency(p.get("emergency"))
        r4 = w.r
        w.row(15, repeat_header=False)
        w.put(1, 1, "緊\u3000急\n連絡先", h="distributed", v="center")
        w.put(2, 11, "非常勤講師のみ（本人以外で緊急時に連絡が取れる方の氏名、電話番号）", size=8, h="distributed", v="center")
        w.end_row()
        w.row(21, repeat_header=False)
        w.put(1, 1, "")
        w.put(2, 2, "氏名", h="center", v="center")
        w.put(3, 5, ename, h="center", v="center")
        w.put(6, 7, "電話番号", h="center", v="center")
        w.put(8, 11, ephone, v="center")
        w.end_row()
        _merge(w, r4, 1, r4 + 1, 1)

    # ---- 印刷設定
    ws.print_area = f"A1:K{w.r - 1}"
    ws.page_setup.paperSize = 9
    ws.page_setup.orientation = "portrait"
    ws.page_setup.scale = SCALE
    ws.sheet_properties.pageSetUpPr.fitToPage = False
    ws.page_margins.left = ws.page_margins.right = 0.79
    ws.page_margins.top = ws.page_margins.bottom = 0.67
    return wb


# ---------------------------------------------------------------- DB からの収集

def _text_or_date(display, d, era="wareki"):
    """表示用の原表記があればそれを、なければ date から和暦の年月を作る。"""
    if display and str(display).strip():
        return str(display).strip()
    return date_to_text(d, era, "ym") if d else ""


def _ym_tuple(display, d):
    if d:
        return (d.year, d.month)
    key = date_sort_key(display)
    return None if key[0] == 9999 else key


def collect_data(researcher_id, *, gender=None, health=None, nickname=None, nickname_kana=None):
    """DBから様式に必要なデータを集める。

    gender・nickname は、引数があればそれを、なければDB（researcher_private）の値を使う。
    health は、DBに保存しないため、引数だけで受け取る（省略すれば空欄）。
    戻り値: person / education / qualifications / careers / teachings /
            societies / activities / awards
    """
    from app.extensions import db
    from app.models import Researcher
    from app.models.achievement import Achievement
    from app.models.education import (
        EducationActivity,
        EducationActivityCategory,
        EducationActivityCategoryLink,
    )
    from app.models.private import ResearcherPrivate
    from app.models.records import CareerRecord, EducationRecord, Qualification, TeachingAssignment
    from app.models.social import SocialActivity, SocietyMembership
    from app.services.publications import normalize_type

    r = db.session.get(Researcher, researcher_id)
    if r is None or r.deleted_at is not None:
        raise ValueError(f"研究者が見つかりません: {researcher_id}")
    priv = db.session.get(ResearcherPrivate, researcher_id)

    data = {
        "person": {
            "name": r.name_ja, "kana": r.name_kana, "name_en": r.name_en,
            "gender": gender or (priv.gender if priv else None),
            "health": health,
            "nickname": nickname or (priv.nickname if priv else None),
            "nickname_kana": nickname_kana or (priv.nickname_kana if priv else None),
            "birth_date": priv.birth_date if priv else None,
            "nationality": priv.nationality if priv else None,
            "address": priv.address if priv else None,
            "email": priv.email_private if priv else None,
            "phone_home": priv.phone_home if priv else None,
            "phone_mobile": priv.phone_mobile if priv else None,
            "emergency": priv.emergency_contact if priv else None,
        },
        "education": [], "qualifications": [], "careers": [], "teachings": [],
        "societies": [], "activities": [], "awards": [],
    }

    def live(model):
        return db.select(model).where(model.researcher_id == researcher_id, model.deleted_at.is_(None))

    for e in db.session.execute(live(EducationRecord)).scalars():
        data["education"].append({
            "institution": e.institution, "faculty": e.faculty, "department": e.department,
            "course": e.course, "event_type": e.event_type, "degree": e.degree,
            "date_raw": _text_or_date(e.event_date_display, e.event_date), "order": e.display_order,
        })
    for q in db.session.execute(live(Qualification)).scalars():
        data["qualifications"].append({
            "name": q.qualification_name, "registration_number": q.registration_number,
            "issuer": q.issuer, "date_raw": _text_or_date(q.date_display, q.acquired_date),
            "order": q.display_order,
        })
    for c in db.session.execute(live(CareerRecord).order_by(CareerRecord.display_order, CareerRecord.career_id)).scalars():
        data["careers"].append({
            "institution": c.institution, "department": c.department, "position": c.position,
            "start_raw": _text_or_date(c.start_date_display, c.start_date),
            "end_raw": _text_or_date(c.end_date_display, c.end_date),
            "start_ym": _ym_tuple(c.start_date_display, c.start_date) or (0, 0),
            "end_ym": _ym_tuple(c.end_date_display, c.end_date),
            "remarks": c.remarks,
        })
    for t in db.session.execute(live(TeachingAssignment).order_by(TeachingAssignment.display_order, TeachingAssignment.teaching_id)).scalars():
        data["teachings"].append({
            "institution": t.institution, "faculty": t.faculty, "name": t.course_name,
            "start_ym": (t.start_date.year, t.start_date.month) if t.start_date else None,
            "end_ym": (t.end_date.year, t.end_date.month) if t.end_date else None,
        })
    for s in db.session.execute(live(SocietyMembership)).scalars():
        data["societies"].append({
            "name": s.organization_name, "type": s.membership_type,
            "start_raw": date_to_text(s.start_date) if s.start_date else "",
            "end_raw": date_to_text(s.end_date) if s.end_date else "",
            "order": s.display_order,
        })
    for a in db.session.execute(live(SocialActivity)).scalars():
        data["activities"].append({"title": a.title, "date_raw": a.date_display, "order": a.display_order})
    for a, in db.session.execute(
        db.select(EducationActivity)
        .join(EducationActivityCategoryLink, EducationActivityCategoryLink.activity_id == EducationActivity.activity_id)
        .join(EducationActivityCategory, EducationActivityCategory.category_id == EducationActivityCategoryLink.category_id)
        .where(EducationActivity.researcher_id == researcher_id, EducationActivity.deleted_at.is_(None),
               EducationActivityCategory.category_code == "E09")
    ).all():
        data["activities"].append({"title": a.title, "date_raw": a.date_display, "order": a.display_order})
    for a in db.session.execute(live(Achievement)).scalars():
        if normalize_type(a.achievement_type) == "AWARD":
            data["awards"].append({"title": a.title, "date_raw": a.date_display})
    return data


def export_to_file(researcher_id, path, today=None, era="seireki", **person):
    data = collect_data(researcher_id, **person)
    wb = build_workbook(data, today=today, era=era)
    wb.save(path)
    return path
