# 業績管理ツール（Gyoseki）

研究者が、自分の研究・教育・社会活動の記録を、**自分のパソコンの中に**蓄積し、大学へ提出する書類（Excel）を作るための、個人向けの業績管理ツールです。クラウドや所属機関のシステムに依存せず、異動・退職後も、自分のデータを使い続けられます。

*Gyoseki is a local, self-owned achievement record manager for Japanese academics. It keeps publications, career and teaching records on your own computer and exports them as Excel forms.*

## できること

- 業績（著書、学術論文、口頭発表、報告書など）、経歴、学歴、資格、学会、担当授業、教育活動、研究助成、社会貢献の登録・編集
- 和暦・西暦の両方に対応した日付の扱い（原表記を保持）
- Excel（.xlsx）の書き出し：**教育研究業績書**、**履歴書（教員個人調書）**。和暦・西暦を選べます
  - 現在対応している様式は、特定の1大学のものです。他の様式は、今後の課題です
- 公開用の業績一覧ページ（HTML、JSON API、WordPress連携）。MariaDB構成のとき
- バックアップと復元（画面のボタンで、zipに保存）
- 複数の利用者（研究室単位）：管理者が利用者を追加でき、利用者ごとにデータは分かれます（管理者でも、他の人のデータは見られません）

## インストール

配布物は [Releases](https://github.com/ihsorihemuk52967828/gyoseki/releases) から入手します。お使いのパソコンに合ったものを選んでください。

| お使いのパソコン | 配布物 |
|---|---|
| Mac（Apple Silicon、M1以降） | `Gyoseki-x.y.z.dmg` |
| Windows（通常のIntel／AMD） | `Gyoseki-x.y.z-windows-x64.zip` |
| Windows（ARM） | `Gyoseki-x.y.z-windows-arm64.zip` |
| Linux（通常のIntel／AMD） | `Gyoseki-x.y.z-linux-x64.tar.gz` |
| Linux（ARM） | `Gyoseki-x.y.z-linux-arm64.tar.gz` |

Intel Mac向けの配布物は、まだありません（ソースからの実行は、下を参照）。

### macOS

1. ディスクイメージを開き、`はじめにお読みください.txt` を読んでから、`Gyoseki` を `Applications` へドラッグします。
2. `Applications` の `Gyoseki` を、ダブルクリックします。ブラウザに画面が開きます。

**初めて開くとき**：このアプリは、Apple の審査（年額の費用が必要）を受けていません。USBメモリや共有フォルダで受け取った場合は、そのまま開きます。インターネットからダウンロードした場合は、最初の1回だけ、次の操作が必要です。

1. 「開いていません」と表示されたら、「ゴミ箱に入れる」は押さずに、「完了」を押します。
2. 「システム設定」→「プライバシーとセキュリティ」を開きます。
3. 下へ進み、Gyoseki の横の「このまま開く」を押して、パスワードを入力します。

### Windows

1. zipを展開し、できた `Gyoseki` フォルダを、置きたい場所へ移します。インストール作業はありません。
2. フォルダの中の `Gyoseki.exe` をダブルクリックします。黒いウインドウが開き、ブラウザに画面が開きます。
3. 黒いウインドウは、Gyosekiが動いている間、開いたままにしてください。終了するときは、このウインドウを閉じます。ブラウザのタブを閉じても、Gyosekiは終了しません。

**初めて開くとき**：このアプリは、コード署名（年額の費用が必要）を受けていません。インターネットからダウンロードした場合は、最初の1回だけ、「WindowsによってPCが保護されました」と表示されることがあります。その場合は「詳細情報」を押し、「実行」を押してください。

### Linux

1. tar.gzを展開し、できた `Gyoseki` フォルダを、置きたい場所へ移します。インストール作業はありません。
2. ターミナルで、そのフォルダの中の `Gyoseki` を実行します。ブラウザに画面が開きます。

```bash
./Gyoseki/Gyoseki
```

3. 終了するときは、実行したターミナルで Ctrl+C を押します。ブラウザのタブを閉じても、Gyosekiは終了しません。

ブラウザに「このフォームは安全ではありません」という警告が出る場合があります。接続先はお使いのパソコンの中（127.0.0.1）だけですので、そのまま進めてください。

## 使い方

1. **初期設定**：初めて開くと、氏名、ユーザー名、パスワード（12文字以上）を登録します。
2. **復旧用の符号**：登録の直後に、20文字の符号が、1回だけ表示されます。紙に書き写して、安全な場所に保管してください。
3. 上のメニューから、業績、その他の記録、研究者情報、Excel出力を使います。
4. **終了**：画面の右下の「終了」を押します。Windows版では起動時に開いた黒いウインドウを閉じる方法、Linux版では実行したターミナルでCtrl+Cを押す方法でも終了できます。

起動時に、GitHubの配布ページに新しい版があるかどうかを確認します。新しい版があるときだけ画面で知らせ、自動では置き換えません。確認では版の情報だけを問い合わせ、業績データは送りません。知らせの中の「起動時の確認を止める」で止めることができ、画面上部の版表示の横の「新しい版を確認」で、その場でも確認できます。MariaDBで動かすサーバー運用では、確認しません。

### データの場所

次の場所に保存されます（`data.sqlite` が、データベースです）。Windows版とLinux版では、起動時に表示される「データの保存先」でも確認できます。

- macOS：書類フォルダの `Gyoseki`
- Windows：`%LOCALAPPDATA%\Gyoseki`
- Linux：`~/.local/share/Gyoseki`（環境変数 `XDG_DATA_HOME` を設定している場合は、その下の `Gyoseki`）

データは暗号化されません。パスワードは、一方向のハッシュで保存されます。パソコンの紛失に備えて、お使いのOSのディスクの暗号化（macOSのFileVaultなど）を有効にしてください。

### バックアップ

メニューの「バックアップ」から、zipに保存できます。パソコンの外（USBメモリなど）にも、保管してください。zipには、個人情報が含まれます。復元するときは、現在のデータが、自動で保存されます（直近5つ）。

### パスワードを忘れたとき

ログイン画面の「パスワードを忘れた方」から、ユーザー名と復旧用の符号で、再設定できます。再設定すると、新しい符号が発行されます。符号を控えていない場合は、メニュー「復旧用の符号」から、いつでも発行できます（ログイン後）。

## ソースからの実行

Python 3.14 で確認しています。

```bash
git clone https://github.com/ihsorihemuk52967828/gyoseki.git
cd gyoseki
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python launcher.py
```

`launcher.py` は、空いているポートを選んで起動し、ブラウザを開きます。データの保存先を変えるときは、環境変数 `GYOSEKI_HOME` を指定します。

### テスト

```bash
FLASK_SECRET_KEY=test DATABASE_URL=sqlite:// python -m unittest discover -s tests -t .
```

### MariaDB で動かす（複数人・公開ページ向け）

`.env`（`.env.example` を参照）に `DB_NAME` などを設定すると、SQLite ではなく MariaDB に接続します。Docker Compose の構成は `README_Docker.md` を参照してください。

### 配布用ディスクイメージの作成

`tools/make_dmg.sh` を、macOS で実行します（`.venv-build`、`create-dmg` が必要です）。

```bash
tools/make_dmg.sh 0.1.0
```

## ライセンス

GNU General Public License v3.0 以降（GPL-3.0-or-later）。Copyright (C) 2026 久米ひろし。

全文は [LICENSE](LICENSE)、同梱する第三者のソフトウェアの表示は [THIRD_PARTY_NOTICES.txt](THIRD_PARTY_NOTICES.txt) を参照してください。
