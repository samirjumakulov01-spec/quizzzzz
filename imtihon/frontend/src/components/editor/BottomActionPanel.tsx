import { usePreferences } from "../../contexts/PreferencesContext";
import { Button } from "../ui";

export interface BottomActions {
  onAddQuestion: () => void;
  onNewRound: () => void;
  onQuestionBank: () => void;
  onCsvImport: () => void;
  onJsonImport: () => void;
  onJsonExport: () => void;
  onSave: () => void;
  onNext: () => void;
  onBack: () => void;
  canBack: boolean;
  canNext: boolean;
  saving: boolean;
  dirty: boolean;
  exporting: boolean;
  step: number;
  totalSteps: number;
}

/** Fixed bottom action bar of the quiz editor. Every button performs a real API action. */
export default function BottomActionPanel(p: BottomActions) {
  const { t } = usePreferences();
  return (
    <div className="fixed inset-x-0 bottom-0 z-30 border-t border-border bg-surface/95 backdrop-blur lg:start-64">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-2 px-4 py-3 sm:px-6">
        <div className="flex flex-wrap gap-2">
          <Button size="sm" onClick={p.onAddQuestion}>+ {t("editor.add_question")}</Button>
          <Button size="sm" variant="secondary" onClick={p.onNewRound}>{t("editor.new_round")}</Button>
          <Button size="sm" variant="secondary" onClick={p.onQuestionBank}>{t("editor.question_bank")}</Button>
          <Button size="sm" variant="secondary" onClick={p.onCsvImport}>{t("editor.csv_import")}</Button>
          <Button size="sm" variant="secondary" onClick={p.onJsonImport}>{t("editor.json_import")}</Button>
          <Button size="sm" variant="secondary" onClick={p.onJsonExport} loading={p.exporting}>{t("editor.json_export")}</Button>
        </div>
        <div className="ms-auto flex items-center gap-2">
          <span className={`hidden text-xs sm:inline ${p.dirty ? "text-warning" : "text-muted"}`}>
            {p.saving ? t("common.saving") : p.dirty ? t("editor.unsaved") : t("editor.all_saved")}
          </span>
          <span className="hidden text-xs text-muted md:inline">{t("editor.step", { current: p.step, total: p.totalSteps })}</span>
          <Button size="sm" variant="ghost" onClick={p.onBack} disabled={!p.canBack}>{t("common.back")}</Button>
          <Button size="sm" variant="secondary" onClick={p.onSave} loading={p.saving} disabled={!p.dirty && !p.saving}>{t("common.save")}</Button>
          <Button size="sm" onClick={p.onNext} disabled={!p.canNext}>{t("common.next")}</Button>
        </div>
      </div>
    </div>
  );
}
