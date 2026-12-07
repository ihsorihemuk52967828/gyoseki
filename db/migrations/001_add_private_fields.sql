-- researcher_private に、履歴書で使う項目を追加する（性別、学内通称、そのフリガナ）。
-- 健康状態は、保存しない（出力画面で、そのつど入力する）。
-- 何度実行しても、同じ結果になる。

ALTER TABLE researcher_private
  ADD COLUMN IF NOT EXISTS gender VARCHAR(20) NULL,
  ADD COLUMN IF NOT EXISTS nickname VARCHAR(100) NULL,
  ADD COLUMN IF NOT EXISTS nickname_kana VARCHAR(100) NULL;

SHOW COLUMNS FROM researcher_private;
