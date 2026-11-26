import { useMemo, useRef, useState } from "react";
import { usePreferences } from "../../contexts/PreferencesContext";
import { useToast } from "../../contexts/ToastContext";
import type { TranslationKey } from "../../i18n";
import { errorMessage } from "../../services/api";
import { bankApi, questionApi } from "../../services/endpoints";
import type { ColumnMapping, ImportCommitResult, ImportReport, ImportRow, QuestionDraft } from "../../types";
import { Badge, Button, cx, Modal, Select, Toggle } from "../ui";
import QuestionForm, { toDraft } from "./QuestionForm";

interface Props {
  open: boolean;
  onClose: () => void;
  format: "csv" | "json";
  quizId?: number | null;
  roundId?: number | null;
  onImported: (result: ImportCommitResult) => void;
}

const DELIMS: { value: string; label: string }[] = [
  { value: "", label: "auto" },
  { value: ",", label: ", (comma)" },
  { value: ";", label: "; (semicolon)" },
  { value: "\\t", label: "TAB" },
  { value: "|", label: "| (pipe)" },
];
const SINGLE_FIELDS: (keyof ColumnMapping)[] = ["text", "correct", "explanation", "difficulty", "time_limit", "points", "topic", "question_type", "tags", "round"];
const FIELD_LABEL: Partial<Record<keyof ColumnMapping, TranslationKey>> = {
  text: "import.field.text",
  correct: "import.field.correct",
  explanation: "question.explanation",
  difficulty: "question.difficulty",
  time_limit: "question.timer",
  points: "question.points",
  topic: "question.topic",
  question_type: "question.type",
  tags: "question.tags",
  round: "quiz.round_optional",
};

export default function ImportWizard({ open, onClose, format, quizId, roundId, onImported }: Props) {
  const { t } = usePreferences();
  const toast = useToast();
  const fileInput = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [report, setReport] = useState<ImportReport | null>(null);
  const [rows, setRows] = useState<ImportRow[]>([]);
  const [delimiter, setDelimiter] = useState("");
  const [hasHeader, setHasHeader] = useState<"auto" | "true" | "false">("auto");
  const [mapping, setMapping] = useState<ColumnMapping | null>(null);
  const [onlyErrors, setOnlyErrors] = useState(false);
  const [skipDuplicates, setSkipDuplicates] = useState(true);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<ImportCommitResult | null>(null);
  const [editing, setEditing] = useState<ImportRow | null>(null);

  const reset = () => {
    setFile(null);
    setReport(null);
    setRows([]);
    setMapping(null);
    setResult(null);
    setDelimiter("");
    setHasHeader("auto");
  };
  const close = () => {
    reset();
    onClose();
  };

  const parse = async (f: File, opts: { mapping?: ColumnMapping | null } = {}) => {
    setBusy(true);
    try {
      const rep = await bankApi.preview(f, { delimiter, hasHeader, mapping: opts.mapping ?? null });
      setReport(rep);
      setRows(rep.rows);
      setMapping(rep.mapping);
      setResult(null);
    } catch (err) {
      toast.error(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const pick = (f: File | undefined) => {
    if (!f) return;
    setFile(f);
    void parse(f);
  };

  const visible = useMemo(() => (onlyErrors ? rows.filter((r) => r.status !== "valid") : rows), [rows, onlyErrors]);
  const importable = rows.filter((r) => r.status === "valid" || (r.status === "duplicate" && !skipDuplicates));

  const commit = async (subset: ImportRow[]) => {
    setBusy(true);
    try {
      const res = await bankApi.commit(
        subset.map((r) => ({ row: r.row, data: r.data })),
        { quiz: quizId ?? null, round: roundId ?? null, skip_duplicates: skipDuplicates, source: format },
      );
      setResult(res);
      // keep failed rows in the table for correction and retry
      const failed = new Map(res.failed.map((f) => [f.row, f]));
      setRows((prev) =>
        prev
          .filter((r) => failed.has(r.row) || (r.status === "invalid" && !subset.includes(r)))
          .map((r) => (failed.has(r.row) ? { ...r, status: "invalid" as ImportRow["status"], errors: failed.get(r.row)!.errors } : r)),
      );
      toast.success(t("import.done", res.summary));
      onImported(res);
    } catch (err) {
      toast.error(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const saveRow = async (draft: QuestionDraft) => {
    if (!editing) return;
    const check = await questionApi.preview(draft);
    setRows((prev) =>
      prev.map((r) =>
        r.row === editing.row
          ? { ...r, data: { ...check.question, round: r.data.round }, errors: check.errors, status: (check.valid ? "valid" : "invalid") as ImportRow["status"], duplicate: false }
          : r,
      ),
    );
    setEditing(null);
  };

  const headers = report?.headers ?? [];
  const colSelect = (field: keyof ColumnMapping) => (
    <Select
      key={field}
      label={t(FIELD_LABEL[field] ?? "common.title")}
      value={String((mapping?.[field] as number | null) ?? "")}
      onChange={(e) => setMapping((m) => (m ? { ...m, [field]: e.target.value === "" ? null : Number(e.target.value) } : m))}
    >
      <option value="">{t("import.field.ignore")}</option>
      {headers.map((h, i) => <option key={i} value={i}>{i + 1}. {h}</option>)}
    </Select>
  );

  return (
    <>
      <Modal
        open={open}
        onClose={close}
        wide
        title={`${t("import.title")} · ${format.toUpperCase()}`}
        footer={
          report && (
            <>
              <div className="me-auto min-w-[200px]"><Toggle checked={skipDuplicates} onChange={setSkipDuplicates} label={t("import.skip_duplicates")} /></div>
              <Button variant="secondary" onClick={reset}>{t("common.back")}</Button>
              {result && rows.some((r) => r.status === "valid") ? (
                <Button onClick={() => commit(rows.filter((r) => r.status === "valid"))} loading={busy}>{t("import.retry_failed")}</Button>
              ) : (
                <Button onClick={() => commit(importable)} loading={busy} disabled={!importable.length || !!result}>
                  {t("import.import_valid", { count: importable.length })}
                </Button>
              )}
            </>
          )
        }
      >
        {!report ? (
          <div
            className="flex cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed border-border p-12 text-center hover:border-accent"
            onClick={() => fileInput.current?.click()}
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => {
              e.preventDefault();
              pick(e.dataTransfer.files[0]);
            }}
          >
            <div className="text-4xl" aria-hidden>⇪</div>
            <p className="mt-3 font-medium text-text">{t("import.drop")}</p>
            <p className="mt-1 text-xs text-muted">{t("import.formats")}</p>
            {busy && <p className="mt-3 text-sm text-accent">{t("common.loading")}</p>}
            <input ref={fileInput} type="file" hidden accept={format === "json" ? ".json,application/json" : ".csv,.tsv,.txt,text/csv"}
              onChange={(e) => pick(e.target.files?.[0])} />
          </div>
        ) : (
          <div className="space-y-4">
            {report.file_errors.length > 0 && (
              <div role="alert" className="rounded-xl bg-danger/10 px-4 py-2 text-sm text-danger">{report.file_errors.join(" ")}</div>
            )}
            <div className="flex flex-wrap items-center gap-2 text-sm">
              <span className="font-medium text-text">{file?.name}</span>
              {report.format === "csv" && (
                <Badge>{t("import.detected", { delimiter: report.delimiter === "\t" ? "TAB" : `"${report.delimiter}"`, encoding: report.encoding })}</Badge>
              )}
              <Badge>{t("import.rows_total", { total: report.summary.total })}</Badge>
              <Badge tone="success">{t("import.valid", { count: rows.filter((r) => r.status === "valid").length })}</Badge>
              <Badge tone="danger">{t("import.invalid", { count: rows.filter((r) => r.status === "invalid").length })}</Badge>
              <Badge tone="warning">{t("import.duplicates", { count: rows.filter((r) => r.status === "duplicate").length })}</Badge>
            </div>
            {result && <div className="rounded-xl bg-success/10 px-4 py-2 text-sm text-success">{t("import.done", result.summary)}</div>}
            {report.unknown_headers.length > 0 && (
              <p className="text-xs text-muted">{t("import.unknown_columns", { cols: report.unknown_headers.join(", ") })}</p>
            )}

            {report.format === "csv" && file && (
              <details className="rounded-xl border border-border p-3">
                <summary className="cursor-pointer text-sm font-medium text-text">{t("import.mapping")}</summary>
                <div className="mt-3 grid gap-3 sm:grid-cols-3">
                  <Select label="Delimiter" value={delimiter} onChange={(e) => setDelimiter(e.target.value)}>
                    {DELIMS.map((d) => <option key={d.label} value={d.value}>{d.label}</option>)}
                  </Select>
                  <Select label={t("import.header")} value={hasHeader} onChange={(e) => setHasHeader(e.target.value as typeof hasHeader)}>
                    <option value="auto">auto</option>
                    <option value="true">{t("common.yes")}</option>
                    <option value="false">{t("common.no")}</option>
                  </Select>
                  {SINGLE_FIELDS.map(colSelect)}
                  <div className="sm:col-span-3">
                    <span className="mb-1.5 block text-sm font-medium text-text">{t("import.field.options")}</span>
                    <div className="flex flex-wrap gap-2">
                      {headers.map((h, i) => {
                        const on = mapping?.options.includes(i);
                        return (
                          <button key={i} type="button"
                            onClick={() => setMapping((m) => m && ({ ...m, options: on ? m.options.filter((x) => x !== i) : [...m.options, i].sort((a, b) => a - b) }))}
                            className={cx("rounded-lg border px-2 py-1 text-xs", on ? "border-accent bg-accent-soft text-accent" : "border-border text-muted")}>
                            {i + 1}. {h}
                          </button>
                        );
                      })}
                    </div>
                  </div>
                </div>
                <Button className="mt-3" size="sm" onClick={() => parse(file, { mapping })} loading={busy}>{t("import.reparse")}</Button>
              </details>
            )}

            <Toggle checked={onlyErrors} onChange={setOnlyErrors} label={t("import.only_errors")} />
            <div className="max-h-[45vh] overflow-auto rounded-xl border border-border">
              <table className="w-full text-sm">
                <thead className="sticky top-0 bg-surface-2 text-xs uppercase text-muted">
                  <tr>
                    <th className="px-3 py-2 text-start">#</th>
                    <th className="px-3 py-2 text-start">{t("common.question")}</th>
                    <th className="px-3 py-2 text-start">{t("question.options")}</th>
                    <th className="px-3 py-2 text-start">{t("common.status")}</th>
                    <th />
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {visible.map((r) => (
                    <tr key={r.row} className={r.status === "invalid" ? "bg-danger/5" : r.status === "duplicate" ? "bg-warning/5" : ""}>
                      <td className="px-3 py-2 text-muted">{r.row}</td>
                      <td className="max-w-xs px-3 py-2 text-text">
                        <div className="line-clamp-2">{r.data.text || <i className="text-muted">—</i>}</div>
                        {r.errors.map((e) => <div key={e} className="text-xs text-danger">{e}</div>)}
                        {r.warnings.map((w) => <div key={w} className="text-xs text-warning">{w}</div>)}
                      </td>
                      <td className="px-3 py-2 text-xs text-muted">
                        {(r.data.options ?? []).map((o, i) => (
                          <span key={i} className={cx("me-2 inline-block", o.is_correct && "font-semibold text-success")}>{o.is_correct ? "✓" : "•"} {o.text}</span>
                        ))}
                      </td>
                      <td className="px-3 py-2">
                        <Badge tone={r.status === "valid" ? "success" : r.status === "invalid" ? "danger" : "warning"}>{r.status}</Badge>
                      </td>
                      <td className="px-3 py-2 text-end">
                        <Button size="sm" variant="ghost" onClick={() => setEditing(r)}>{t("import.fix_row")}</Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </Modal>
      <QuestionForm
        open={!!editing}
        initial={editing ? toDraft(editing.data) : null}
        title={editing ? t("import.row", { row: editing.row }) : ""}
        onClose={() => setEditing(null)}
        onSave={saveRow}
      />
    </>
  );
}
