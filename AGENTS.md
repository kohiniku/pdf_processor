ローカルで動く「PDF全文OCR抽出アプリ」のAIエージェント用定義ファイルです。
共通の開発ポリシは既存指示を前提とし、この依頼では案件固有要件のみ扱ってください。

前提:
- GLM-OCR は Ollama ですでに利用可能
- Ollama 上のモデル名は `glm-ocr:latest`
- Ollama は `http://localhost:11434` で起動している
- OCR バックエンドは Ollama の `/api/generate` を使う
- クラウドAPIは使わない

目的:
- ユーザーが PDF ファイルを1つアップロードする
- backend が GLM-OCR を使って全文テキストを抽出する
- 抽出結果を画面表示する
- 結果を txt / md で保存できるようにする

技術要件:
- Frontend: React + TypeScript
- Backend: FastAPI + Python 3.12+
- Python package manager: uv
- Container: Docker / Docker Compose
- Environment variables: dotenv
- UI から直接 Ollama を呼ばず、必ず backend 経由にする

GLM-OCR 連携要件:
- 可能なら公式の GLM-OCR SDK を利用する
- Ollama 向け設定を backend 側に閉じ込める
- 接続設定は .env から切り替え可能にする
- 初期設定では `enable_layout: false` にする
- PDF はページ順を維持して全文を連結する
- UTF-8 で保存する

機能要件:
1. PDF 1件アップロード
2. OCR 実行中の進捗表示
3. 抽出全文のプレビュー表示
4. `output/<pdfファイル名>/result.txt` 保存
5. `output/<pdfファイル名>/result.md` 保存
6. 利用者向けエラーメッセージと内部ログを分離
7. 一時ファイルは確実にクリーンアップする

成果物:
- frontend
- backend
- docker-compose.yml
- Dockerfile 群
- .env.example
- README.md

README に必ず含める内容:
- Ollama の事前起動条件
- `ollama list` で `glm-ocr:latest` を確認する手順
- アプリ起動手順
- 動作確認手順
- 保存先説明
- 設定項目一覧
- 制約事項

進め方:
- まず現状構成を確認
- 次に実装方針を 5〜10 項目で簡潔に示す
- その後に必要最小限の差分で実装
- 最後に検証結果、起動手順、未解決事項をまとめる
- 可能なら起動確認まで行う

完了条件:
- Docker Compose で起動できる
- PDF を指定すると OCR が実行される
- 結果が画面表示される
- txt / md 保存ができる
- README の手順だけで再現できる