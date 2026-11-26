import { Button, ErrorState, Loading, PageHeader, StatCard, Table } from "../../components/ui";
import { usePreferences } from "../../contexts/PreferencesContext";
import { useToast } from "../../contexts/ToastContext";
import { useAsync } from "../../hooks/useAsync";
import { downloadFile, errorMessage } from "../../services/api";
import { adminApi } from "../../services/endpoints";

export default function AdminReports() {
  const { t } = usePreferences();
  const toast = useToast();
  const { data, loading, error, reload } = useAsync(() => adminApi.reports(), []);
  if (loading) return <Loading />;
  if (error || !data) return <ErrorState message={error ?? ""} onRetry={reload} />;
  return (
    <div className="space-y-6">
      <PageHeader
        title={t("nav.reports")}
        actions={<Button variant="secondary" onClick={() => downloadFile("/admin/reports/?type=csv", "imtihon-report.csv").catch((e) => toast.error(errorMessage(e)))}>{t("admin.download_csv")}</Button>}
      />
      <div className="grid grid-cols-2 gap-3">
        <StatCard label={t("dash.results")} value={data.total_results} />
        <StatCard label={t("admin.average")} value={`${data.average_percentage}%`} />
      </div>
      <Table head={[t("common.title"), t("admin.owner"), t("dash.results"), t("admin.average"), t("play.passed")]}>
        {data.quizzes.map((q) => (
          <tr key={q.quiz_id}>
            <td className="px-3 py-2 font-medium text-text">{q.title}</td>
            <td className="px-3 py-2 text-muted">{q.owner}</td>
            <td className="px-3 py-2 tabular-nums">{q.results}</td>
            <td className="px-3 py-2 tabular-nums">{q.average_percentage}%</td>
            <td className="px-3 py-2 tabular-nums">{q.passed}</td>
          </tr>
        ))}
      </Table>
    </div>
  );
}
