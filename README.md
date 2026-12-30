# C109 サークルマップ

コミックマーケット109向けのオフライン対応サークルマップPWAです。当日の通信量と電池消費を抑え、サークル情報とマップを確認できます。

## 主な機能

- サークル情報（サークル名、スペース番号、日程、ジャンル、優先度、メモ）の登録・編集・削除
- 買うものと金額のメモ、サークル別・日別の合計金額表示
- スペース番号をホール・島・番号のドラムで選ぶピッカー
- ホールを最初から一覧表示し、そのまま島と番号を選べるスペースピッカー
- 左スワイプでの削除と元に戻す（タッチ・ペン操作）
- 日程・ジャンル・優先度による絞り込み、検索、訪問チェック、並び替え
- サークルマップの表示とピンチズーム・パン操作
- カスタムマップ画像・PDFの読み込みとページ切り替え
- LocalStorageとIndexedDBへのデータ保存
- JSONのエクスポート・インポート
- 通信タブでのAIチャット（オンライン時）
- PWAとしてホーム画面に追加し、オフラインで利用

## 使い方

### アクセスとインストール

- URL: https://cmap.aosy.f5.si
- 初回はオンラインで開き、ブラウザの「ホーム画面に追加」からPWAとしてインストールします。
- コミケ当日はオフラインでも使えます。コミケ前日までに一度開いてキャッシュを完了してください。
- PDFの取り込み機能は初回利用時にオンラインで読み込みます。オフラインで使う場合は事前にオンラインで一度PDFを取り込んでください。
- マップはピンチまたはホイールで拡大縮小し、ドラッグで移動します。「リセット」で全体表示に戻ります。

### データの保存とバックアップ

- サークル情報やチェック状態はLocalStorage、カスタムマップはIndexedDB、アプリ本体とマップ画像はService Workerのキャッシュに保存されます。
- ブラウザのサイトデータ削除、プライベートモード、ストレージ不足、長時間未使用による自動削除でデータが消えることがあります。
- 設定画面のエクスポートとインポートでバックアップと別端末への移行ができます。
- 設定画面の「すべてのデータを削除」はアプリ内のユーザーデータを削除し、アプリキャッシュは残します。

## 開発

### ビルドとデプロイ

DockerイメージはGitHub Actionsでビルドし、mainへマージすると本番環境へ反映されます。コードを変更しただけでは本番環境に反映されません。

### ローカル開発

```bash
npm ci
npm run dev
```

### チェックとテスト

```bash
npm run check
node --test tests/storage-events.test.mjs
```

### C109マップの生成

公式PDFの図形情報（ブロックの矩形と区切り線）だけを読み、配色・フォント・装飾は使いません。Python 3とPyMuPDFが必要です。

```bash
python3 prototypes/c109-map/generate_c109_svg.py /path/to/C109Map_all_B4.pdf
python3 prototypes/c109-map/generate_c109_overview.py
python3 prototypes/c109-map/verify_c109_svg.py
```

生成した `prototypes/c109-map/svg/{east123,east7,west12,south12}.svg` を `app/maps/map_<エリア>.svg` に、`overview.svg` を `app/maps/map_overview.svg` にコピーします。

## ファイル構成

```text
app/                        アプリ本体（HTML/CSS/JS、マップ、アイコン、Service Worker）
nginx/                      Nginx設定テンプレート
prototypes/c109-map/        C109マップSVGの生成・検証
templates/, docs/inkscape/  Inkscape用テンプレートと編集元
tests/                      テスト
compose.yaml                Docker Compose設定
Dockerfile                  アプリ本体のイメージ定義
.github/workflows/          CI・デプロイ
```

## コミックマーケット109 情報

- 開催日: 2026年12月29日(火)〜31日(木)（3日間）
- 会場: 東京ビッグサイト
- 公式案内: [コミックマーケット109のご案内](https://www.comiket.co.jp/info-a/C109/C109Info.html)

## ライセンス

Private - 個人利用

## 作成者

aosy
