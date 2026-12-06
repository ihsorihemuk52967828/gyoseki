# 業績管理ツール（試用版）Docker で動かす手順

ターミナルを使います。Python や MariaDB を、手元の環境に入れる必要はありません。

## 必要なもの

- Docker が動く環境（Docker Desktop、OrbStack、colima など）
- 次の2つのフォルダを、同じ親フォルダに置く
  - `research-profile`（このフォルダ）
  - `research-profile-data`（試用データ）

別の場所に置く場合は、起動時に `DATA_DIR=/試用データのパス` を付けます。

## 起動

`docker compose` が使えない環境では、`docker-compose`（ハイフンあり）と読み替えてください。

```bash
cd research-profile
docker compose up -d --build
```

初回は、イメージの取得とデータの読み込みに、1〜2分かかります。

## 管理者を作る（最初の1回）

```bash
docker compose run --rm app python create_admin.py
```

ユーザー名（英数字と `. _ -`）と、パスワード（12文字以上）を入力します。

## 使う

ブラウザで http://127.0.0.1:5050/auth/login を開き、ログインします。

- 業績一覧：「業績一覧」
- Excel出力：「Excel出力」（教育研究業績書、履歴書）
- 研究者情報の編集：「研究者情報」

## 止める・再開する

```bash
docker compose down        # 止める（データは残ります）
docker compose up -d       # 再開
```

## データの場所とバックアップ

データは、このフォルダの `data/` に保存されます。止めてから、`data/` を丸ごとコピーすれば、バックアップになります。

## 最初からやり直す（入力したデータは消えます）

```bash
docker compose down
rm -rf data/db
docker compose up -d
```

## うまくいかないとき

- ポート5050が使用中：`APP_PORT=5051 docker compose up -d` とし、`:5051` で開く
- 初期データが入らない（テーブルがない）：Docker が、試用データのフォルダを共有できていません。colima の場合は、`~/.colima/default/colima.yaml` の `mounts:` に、フォルダの場所を追加して、`colima stop` → `colima start` を実行します。Docker Desktop や OrbStack では、通常は不要です
- ログの確認：`docker compose logs db`、`docker compose logs app`

## 注意

- このツールは、手元のPCで使う試用版です。外部には公開しないでください（待ち受けは `127.0.0.1` のみです）
- DBのパスワードは、試用のため固定値です。DBのポートは、外に出していません
