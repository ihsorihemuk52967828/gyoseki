-- 復旧用の符号（パスワードを忘れたときの再設定）
ALTER TABLE admin_users
  ADD COLUMN IF NOT EXISTS recovery_code_hash VARCHAR(255) NULL;
