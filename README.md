# PDF OCR Extractor

ローカルで動作する PDF 全文 OCR 抽出アプリです。frontend から PDF を 1 件アップロードすると、backend が Ollama 上の `glm-ocr:latest` を利用して全文を抽出し、画面プレビュー、`txt` / `md` の保存結果、SQLite による抽出履歴を提供します。通常モードに加えて、脚注や注釈を落として本文優先で抽出する論文モードも利用できます。

## 前提条件

- Docker / Docker Compose が利用できること
- ホストマシンで Ollama が起動していること
- `glm-ocr:latest` が Ollama に配置済みであること

### Ollama の事前起動条件

1. Ollama をホストで起動します。
2. モデルが利用可能か確認します。

```bash
ollama list
```

出力に `glm-ocr:latest` が含まれることを確認してください。表示されない場合は事前に取得してください。

## 構成

- `backend/`: FastAPI アプリケーションと OCR 実装
- `frontend/`: React + TypeScript + Vite の UI と Nginx 配信設定
- `output/`: OCR 完了後の保存先
- `output/history.sqlite3`: 保存済み OCR 履歴
- `tmp/`: OCR 実行時の一時ファイル置き場
- `docker-compose.yml`: frontend / backend 起動定義

## 設定項目一覧

`.env.example` を `.env` にコピーして利用します。

| 変数名 | 既定値 | 説明 |
| --- | --- | --- |
| `BACKEND_PORT` | `8000` | backend 公開ポート |
| `FRONTEND_PORT` | `8080` | frontend 公開ポート |
| `CORS_ORIGINS` | `http://localhost:8080,http://localhost:5173` | backend の CORS 許可元 |
| `OUTPUT_ROOT` | `/app/output` | backend 内の保存先ルート |
| `TEMP_ROOT` | `/app/tmp` | backend 内の一時ファイルルート |
| `HISTORY_DB_PATH` | `output/history.sqlite3` | OCR 履歴を保存する SQLite ファイル |
| `OLLAMA_BASE_URL` | `http://host.docker.internal:11434` | backend から接続する Ollama URL |
| `OLLAMA_MODEL` | `glm-ocr:latest` | 利用する Ollama モデル名 |
| `OLLAMA_TIMEOUT_SECONDS` | `180` | Ollama 呼び出しタイムアウト秒数 |
| `OLLAMA_KEEP_ALIVE` | `0s` | 各 OCR リクエスト後に Ollama runner を解放する時間 |
| `ENABLE_LAYOUT` | `false` | レイアウト重視モードの切り替え |
| `PDF_RENDER_SCALE` | `2.0` | PDF ページの画像化倍率 |
| `PDF_MAX_IMAGE_DIMENSION` | `1536` | OCR に送るページ画像の最大長辺ピクセル |
| `OCR_PROMPT_PAPER` | academic paper 向け既定 prompt | 論文モードで本文のみを抽出するための prompt |
| `VITE_API_BASE_URL` | `/api` | frontend が参照する API ベースパス |

## アプリ起動手順

1. 環境変数ファイルを作成します。

```bash
cp .env.example .env
```

2. 必要に応じて `.env` の `OLLAMA_BASE_URL` を調整します。
   Docker Compose 利用時は既定の `http://host.docker.internal:11434` のままで構いません。
   backend をホストで直接起動する場合は `http://localhost:11434` に変更してください。

3. アプリを起動します。

```bash
docker compose up --build
```

4. ブラウザで `http://localhost:8080` を開きます。

## 動作確認手順

1. 画面で PDF を 1 件選択します。
2. 必要に応じて `通常モード` または `論文モード` を選択します。
3. `OCR を開始` を押します。
4. 進捗バーとページ数表示が更新されることを確認します。
5. 完了後に全文プレビューが表示されることを確認します。
6. `result.txt` と `result.md` のダウンロードリンクが有効になることを確認します。
7. 画面下部の履歴一覧に新しい抽出結果が追加され、モード付きで再表示できることを確認します。

## 保存先説明

OCR 結果は UTF-8 で以下に保存されます。

- `output/<pdfファイル名>/result.txt`
- `output/<pdfファイル名>/result.md`
- `output/history.sqlite3`

`output/history.sqlite3` には抽出履歴のメタデータと本文が保存されるため、backend を再起動しても UI から履歴を参照できます。

論文モードでは、GLM-OCR への prompt を本文抽出寄りに切り替え、脚注、注釈、ページ番号、参考文献、柱、図表キャプションなど本文外の要素を可能な限り除外します。

backend は OCR 実行中に `tmp/` 配下へ一時ファイルを作成し、正常終了・異常終了を問わず削除します。

## ローカル開発

backend:

```bash
uv sync
uv run uvicorn backend.app.main:app --reload --host 0.0.0.0 --port 8000
```

frontend:

```bash
cd frontend
pnpm install
pnpm dev
```

frontend を Vite で起動する場合は `VITE_API_BASE_URL=http://localhost:8000/api` を指定してください。

ローカルで backend を直接起動する場合も `HISTORY_DB_PATH=output/history.sqlite3` のままで利用できます。

## 制約事項

- OCR は backend から Ollama `/api/generate` を順次呼び出すため、ページ数が多い PDF は処理時間が長くなります。
- ページ画像が大きすぎると Ollama / モデル側で失敗することがあるため、backend で長辺を `PDF_MAX_IMAGE_DIMENSION` 以下に抑えています。
- それでもモデル runner が落ちるページでは、backend が自動でより小さい画像に縮小して再試行します。
- 進捗はページ単位の概算であり、1 ページ内の細かな進捗は表示しません。
- 1 回にアップロードできる PDF は 1 件です。
- `ENABLE_LAYOUT=false` を既定としているため、保存結果はレイアウト再現より全文抽出を優先します。
- 論文モードは prompt ベースの制御なので、紙面構造によっては脚注やキャプションが一部残ることがあります。
- 履歴は SQLite 1 ファイルに保存されるため、`output/` を削除すると過去履歴も失われます。
- 本実装はローカル Ollama 前提で、クラウド OCR API は利用しません。
