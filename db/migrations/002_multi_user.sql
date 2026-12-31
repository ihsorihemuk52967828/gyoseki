-- 利用者管理（研究室単位）のための、admin_users の拡張。
--   researcher_id        : 1アカウント＝1研究者の対応づけ
--   must_change_password : 初期パスワードのアカウントに、最初のログイン後の変更を求める
-- 既存の管理者（最初のアカウント）には、既存の研究者の最初の1人を割り当てる。
-- 何度実行しても、同じ結果になる。

ALTER TABLE admin_users
  ADD COLUMN IF NOT EXISTS researcher_id BIGINT UNSIGNED NULL,
  ADD COLUMN IF NOT EXISTS must_change_password TINYINT NOT NULL DEFAULT 0;

ALTER TABLE admin_users
  ADD UNIQUE INDEX IF NOT EXISTS uq_admin_users_researcher (researcher_id),
  ADD CONSTRAINT fk_admin_users_researcher FOREIGN KEY IF NOT EXISTS (researcher_id)
    REFERENCES researchers (researcher_id) ON DELETE SET NULL ON UPDATE CASCADE;

UPDATE admin_users u
JOIN (SELECT MIN(user_id) AS uid FROM admin_users) m ON u.user_id = m.uid
SET u.researcher_id = (SELECT MIN(researcher_id) FROM researchers WHERE deleted_at IS NULL)
WHERE u.researcher_id IS NULL;

SELECT user_id, username, role, researcher_id, must_change_password, is_active FROM admin_users;
