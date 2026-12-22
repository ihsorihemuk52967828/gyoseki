# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 久米ひろし
"""CSV入出力（第1段階）を、別プロセスで確認する（tests/test_csv_io.py から実行）。"""
import csv
import io

from app import create_app
from app.extensions import db
from app.models import Achievement, Person, Researcher
from app.services import csv_io as svc


def build_csv(rows):
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\r\n")
    writer.writerow(svc.HEADERS)
    for row in rows:
        writer.writerow([row.get(h, "") for h in svc.HEADERS])
    return buf.getvalue()


SAMPLE = build_csv([
    {"分類": "著書", "題名": "テストの著書", "日付表示": "令和2年3月",
     "著者": "山田 太郎; 佐藤 花子", "本人担当部分": "第1章、第2章",
     "出版社・発行元": "テスト出版", "ISBN": "9784000000000"},
    {"分類": "学術論文", "題名": "テストの論文", "日付表示": "2023年11月",
     "著者": "山田 太郎、佐藤 花子", "雑誌名": "テスト学会誌", "巻": "5",
     "ページ": "10-20", "査読": "有", "公開": "公開"},
    {"分類": "著書", "題名": "", "日付表示": "令和3年5月"},   # 題名が空＝エラー行
])

app = create_app()
with app.app_context():
    researcher = Researcher(name_ja="山田 太郎")
    db.session.add(researcher)
    db.session.commit()

    # テンプレート
    template = svc.template_csv()
    assert template.splitlines()[0].split(",")[0] == "分類"
    assert "記入例" in template

    # プレビュー
    report = svc.parse(SAMPLE, researcher)
    assert report["fatal"] is None, report["fatal"]
    assert report["summary"] == {"total": 3, "ok": 2, "duplicates": 0, "errors": 1}, report["summary"]
    assert "佐藤 花子" in report["rows"][0]["new_persons"]

    # 確定
    result = svc.commit(report, researcher, None)
    assert result == {"imported": 2, "skipped_duplicates": 0, "skipped_errors": 1}, result

    rows = db.session.execute(
        db.select(Achievement).where(Achievement.researcher_id == researcher.researcher_id)
        .order_by(Achievement.achievement_id)).scalars().all()
    assert len(rows) == 2
    book, paper = rows
    assert book.achievement_type == "BOOK" and book.detail.publisher == "テスト出版"
    assert [a.author_name_display for a in book.authors] == ["山田 太郎", "佐藤 花子"]
    assert book.authors[0].contribution == "第1章、第2章"
    assert book.authors[1].contribution is None
    assert len(book.category_links) == 1
    assert paper.achievement_type == "PAPER" and paper.is_public == 1 and paper.peer_reviewed == 1
    assert paper.detail.journal_name == "テスト学会誌"
    sato = db.session.execute(
        db.select(Person).where(Person.name_ja == "佐藤 花子")).scalars().all()
    assert len(sato) == 1

    # 重複：同じCSVは既定で全て飛ばし、指定すれば追加できる
    report2 = svc.parse(SAMPLE, researcher)
    assert report2["summary"]["duplicates"] == 2, report2["summary"]
    result2 = svc.commit(report2, researcher, None)
    assert result2["imported"] == 0 and result2["skipped_duplicates"] == 2
    result3 = svc.commit(report2, researcher, None, include_duplicates=True)
    assert result3["imported"] == 2

    # Shift_JIS でも読み取れる
    decoded, enc = svc.decode(SAMPLE.encode("cp932"))
    assert enc == "cp932"
    assert svc.parse(decoded, researcher)["summary"]["total"] == 3

    # 必須の列が無いファイルは、致命的なエラーになる
    bad = svc.parse("題名,日付表示\n題名だけ,2020年\n", researcher)
    assert bad["fatal"] is not None

    # 往復：書き出したCSVは、別の研究者には重複なしで取り込める
    exported = svc.export_csv(researcher)
    assert exported.count("\r\n") >= 5   # 見出し＋4件＋末尾
    other = Researcher(name_ja="鈴木 次郎")
    db.session.add(other)
    db.session.commit()
    report4 = svc.parse(exported, other)
    # 書き出し元には重複を許して追加した分が含まれるため、ファイル内の重複として2行が数えられる
    assert report4["summary"]["errors"] == 0 and report4["summary"]["duplicates"] == 2, report4["summary"]
    result4 = svc.commit(report4, other, None, include_duplicates=True)
    assert result4["imported"] == 4, result4
    titles = set(db.session.execute(
        db.select(Achievement.title).where(
            Achievement.researcher_id == other.researcher_id)).scalars())
    assert titles == {"テストの著書", "テストの論文"}

print("OK")
