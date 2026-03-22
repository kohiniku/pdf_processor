import { FormEvent, useEffect, useRef, useState } from "react";

type JobStatus = "queued" | "running" | "completed" | "failed";
type OCRMode = "default" | "paper";

type JobResponse = {
  job_id: string;
  mode: OCRMode;
  status: JobStatus;
  file_name: string;
  message: string;
  progress_current: number;
  progress_total: number;
  progress_percent: number;
  result_text: string | null;
  output_dir: string | null;
  download_urls: Record<string, string>;
  error_message: string | null;
};

type HistoryEntrySummary = {
  job_id: string;
  file_name: string;
  mode: OCRMode;
  created_at: string;
  output_dir: string;
  preview_text: string;
  download_urls: Record<string, string>;
};

type HistoryEntryDetail = HistoryEntrySummary & {
  result_text: string;
};

const apiBaseUrl = import.meta.env.VITE_API_BASE_URL ?? "/api";

const modeLabels: Record<OCRMode, string> = {
  default: "通常モード",
  paper: "論文モード",
};

async function fetchJson<T>(
  input: string,
  init: RequestInit | undefined,
  fallbackMessage: string,
): Promise<T> {
  const response = await fetch(input, init);
  if (!response.ok) {
    const payload = await response.json().catch(() => null);
    throw new Error(payload?.detail ?? fallbackMessage);
  }
  return (await response.json()) as T;
}

function formatHistoryTimestamp(value: string): string {
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) {
    return value;
  }
  return new Intl.DateTimeFormat("ja-JP", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(parsed);
}

function App() {
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [selectedMode, setSelectedMode] = useState<OCRMode>("default");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [jobId, setJobId] = useState<string | null>(null);
  const [job, setJob] = useState<JobResponse | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [historyEntries, setHistoryEntries] = useState<HistoryEntrySummary[]>([]);
  const [historyDetail, setHistoryDetail] = useState<HistoryEntryDetail | null>(null);
  const [selectedHistoryJobId, setSelectedHistoryJobId] = useState<string | null>(null);
  const [historyError, setHistoryError] = useState<string | null>(null);
  const [isHistoryLoading, setIsHistoryLoading] = useState(false);
  const pollTimer = useRef<number | null>(null);

  const loadHistoryDetail = async (nextJobId: string) => {
    setSelectedHistoryJobId(nextJobId);
    try {
      const payload = await fetchJson<HistoryEntryDetail>(
        `${apiBaseUrl}/history/${nextJobId}`,
        undefined,
        "履歴詳細の取得に失敗しました。",
      );
      setHistoryDetail(payload);
      setHistoryError(null);
    } catch (error) {
      setHistoryError(
        error instanceof Error ? error.message : "履歴詳細の取得中にエラーが発生しました。",
      );
    }
  };

  const loadHistory = async (preferredJobId: string | null = null) => {
    setIsHistoryLoading(true);
    try {
      const payload = await fetchJson<HistoryEntrySummary[]>(
        `${apiBaseUrl}/history`,
        undefined,
        "履歴一覧の取得に失敗しました。",
      );
      setHistoryEntries(payload);
      setHistoryError(null);

      const candidateJobId = preferredJobId ?? selectedHistoryJobId ?? payload[0]?.job_id ?? null;
      if (!candidateJobId) {
        setSelectedHistoryJobId(null);
        setHistoryDetail(null);
        return;
      }

      const resolvedJobId = payload.some((entry) => entry.job_id === candidateJobId)
        ? candidateJobId
        : (payload[0]?.job_id ?? null);
      if (!resolvedJobId) {
        setSelectedHistoryJobId(null);
        setHistoryDetail(null);
        return;
      }

      await loadHistoryDetail(resolvedJobId);
    } catch (error) {
      setHistoryError(
        error instanceof Error ? error.message : "履歴一覧の取得中にエラーが発生しました。",
      );
    } finally {
      setIsHistoryLoading(false);
    }
  };

  useEffect(() => {
    void loadHistory();
  }, []);

  useEffect(() => {
    if (!jobId) {
      return undefined;
    }

    const fetchJob = async () => {
      try {
        const payload = await fetchJson<JobResponse>(
          `${apiBaseUrl}/jobs/${jobId}`,
          undefined,
          "OCR ジョブの状態取得に失敗しました。",
        );
        setJob(payload);

        if (payload.status === "completed" || payload.status === "failed") {
          if (pollTimer.current !== null) {
            window.clearInterval(pollTimer.current);
            pollTimer.current = null;
          }
        }
        if (payload.status === "completed") {
          void loadHistory(payload.job_id);
        }
      } catch (error) {
        setErrorMessage(
          error instanceof Error ? error.message : "状態確認中にエラーが発生しました。",
        );
        if (pollTimer.current !== null) {
          window.clearInterval(pollTimer.current);
          pollTimer.current = null;
        }
      }
    };

    void fetchJob();
    pollTimer.current = window.setInterval(() => {
      void fetchJob();
    }, 1200);

    return () => {
      if (pollTimer.current !== null) {
        window.clearInterval(pollTimer.current);
        pollTimer.current = null;
      }
    };
  }, [jobId]);

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!selectedFile) {
      setErrorMessage("PDF ファイルを選択してください。");
      return;
    }

    setIsSubmitting(true);
    setErrorMessage(null);
    setJob(null);

    const formData = new FormData();
    formData.append("file", selectedFile);
    formData.append("mode", selectedMode);

    try {
      const payload = await fetchJson<{ job_id: string }>(
        `${apiBaseUrl}/ocr`,
        {
          method: "POST",
          body: formData,
        },
        "OCR 開始に失敗しました。",
      );
      setJobId(payload.job_id);
    } catch (error) {
      setErrorMessage(error instanceof Error ? error.message : "アップロードに失敗しました。");
    } finally {
      setIsSubmitting(false);
    }
  };

  const statusLabel = (() => {
    if (!job) {
      return "待機中";
    }
    if (job.status === "queued") {
      return "キュー投入済み";
    }
    if (job.status === "running") {
      return "OCR 実行中";
    }
    if (job.status === "completed") {
      return "完了";
    }
    return "失敗";
  })();

  return (
    <main className="app-shell">
      <section className="hero">
        <p className="eyebrow">Local PDF OCR</p>
        <h1>PDF全文OCR抽出アプリ</h1>
        <p className="lead">
          PDF を 1 件アップロードすると backend 経由で GLM-OCR を実行し、全文プレビューと
          UTF-8 の保存結果を返します。論文モードでは脚注や注釈を落として本文優先で抽出します。
        </p>
      </section>

      <section className="panel">
        <form className="upload-form" onSubmit={handleSubmit}>
          <label className="file-picker">
            <span>PDF ファイル</span>
            <input
              type="file"
              accept="application/pdf,.pdf"
              onChange={(event) => {
                const file = event.target.files?.[0] ?? null;
                setSelectedFile(file);
                setJobId(null);
                setJob(null);
                setErrorMessage(null);
              }}
            />
          </label>
          <label className="file-picker mode-picker">
            <span>抽出モード</span>
            <select
              value={selectedMode}
              onChange={(event) => {
                setSelectedMode(event.target.value as OCRMode);
              }}
            >
              <option value="default">通常モード</option>
              <option value="paper">論文モード</option>
            </select>
          </label>
          <button type="submit" disabled={!selectedFile || isSubmitting}>
            {isSubmitting ? "アップロード中..." : "OCR を開始"}
          </button>
        </form>

        {selectedFile ? (
          <p className="selected-file">
            選択中: {selectedFile.name} / {modeLabels[selectedMode]}
          </p>
        ) : (
          <p className="selected-file muted">PDF を 1 件選択してください。</p>
        )}

        <p className="mode-help muted">
          論文モードは脚注、注釈、ページ番号、参考文献などを除外し、本文の流れを優先して抽出します。
        </p>

        {errorMessage ? <p className="error-banner">{errorMessage}</p> : null}
      </section>

      <section className="panel status-panel">
        <div className="status-header">
          <div>
            <p className="eyebrow">Progress</p>
            <h2>{statusLabel}</h2>
          </div>
          <div className="progress-meta">
            <strong>{job?.progress_percent ?? 0}%</strong>
            <span>{job?.message ?? "ジョブ開始待ちです。"}</span>
          </div>
        </div>

        <div className="progress-track" aria-hidden="true">
          <div
            className="progress-fill"
            style={{ width: `${job?.progress_percent ?? 0}%` }}
          />
        </div>

        <div className="status-grid">
          <div className="status-card">
            <span>Job ID</span>
            <strong>{jobId ?? "-"}</strong>
          </div>
          <div className="status-card">
            <span>抽出モード</span>
            <strong>{job ? modeLabels[job.mode] : modeLabels[selectedMode]}</strong>
          </div>
          <div className="status-card">
            <span>処理ページ</span>
            <strong>
              {job?.progress_current ?? 0}/{job?.progress_total ?? 0}
            </strong>
          </div>
          <div className="status-card">
            <span>保存先</span>
            <strong>{job?.output_dir ?? "-"}</strong>
          </div>
        </div>

        {job?.status === "completed" ? (
          <div className="download-actions">
            <a href={job.download_urls.txt} target="_blank" rel="noreferrer">
              result.txt
            </a>
            <a href={job.download_urls.md} target="_blank" rel="noreferrer">
              result.md
            </a>
          </div>
        ) : null}

        {job?.status === "failed" && job.error_message ? (
          <p className="error-banner">{job.error_message}</p>
        ) : null}
      </section>

      <section className="panel preview-panel">
        <div className="preview-header">
          <div>
            <p className="eyebrow">Preview</p>
            <h2>抽出全文</h2>
          </div>
        </div>
        <pre className="preview-body">{job?.result_text ?? "OCR 完了後に全文を表示します。"}</pre>
      </section>

      <section className="panel history-panel">
        <div className="history-header">
          <div>
            <p className="eyebrow">History</p>
            <h2>抽出履歴</h2>
          </div>
          <button
            type="button"
            className="secondary-button"
            onClick={() => void loadHistory(selectedHistoryJobId)}
            disabled={isHistoryLoading}
          >
            {isHistoryLoading ? "更新中..." : "履歴を更新"}
          </button>
        </div>

        {historyError ? <p className="error-banner">{historyError}</p> : null}

        <div className="history-layout">
          <div className="history-list">
            {historyEntries.length > 0 ? (
              historyEntries.map((entry) => (
                <button
                  key={entry.job_id}
                  type="button"
                  className={`history-item${selectedHistoryJobId === entry.job_id ? " active" : ""}`}
                  onClick={() => void loadHistoryDetail(entry.job_id)}
                >
                  <div className="history-item-top">
                    <strong>{entry.file_name}</strong>
                    <span>{formatHistoryTimestamp(entry.created_at)}</span>
                  </div>
                  <span className="mode-badge">{modeLabels[entry.mode]}</span>
                  <p>{entry.preview_text}</p>
                  <small>{entry.output_dir}</small>
                </button>
              ))
            ) : (
              <p className="muted">まだ履歴がありません。</p>
            )}
          </div>

          <div className="history-preview">
            {historyDetail ? (
              <>
                <div className="history-preview-meta">
                  <div>
                    <p className="eyebrow">Selected Entry</p>
                    <h3>{historyDetail.file_name}</h3>
                  </div>
                  <span>{formatHistoryTimestamp(historyDetail.created_at)}</span>
                </div>
                <span className="mode-badge detail-mode-badge">{modeLabels[historyDetail.mode]}</span>
                <p className="history-output-path">{historyDetail.output_dir}</p>
                <div className="download-actions">
                  <a href={historyDetail.download_urls.txt} target="_blank" rel="noreferrer">
                    result.txt
                  </a>
                  <a href={historyDetail.download_urls.md} target="_blank" rel="noreferrer">
                    result.md
                  </a>
                </div>
                <pre className="preview-body history-preview-body">{historyDetail.result_text}</pre>
              </>
            ) : (
              <p className="muted">履歴を選択すると保存済みの抽出結果を表示します。</p>
            )}
          </div>
        </div>
      </section>
    </main>
  );
}

export default App;
