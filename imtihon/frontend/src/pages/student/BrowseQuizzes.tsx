import { useState } from "react";
import { Link } from "react-router-dom";
import { Badge, EmptyState, ErrorState, Input, Loading, PageHeader, Pagination, Select } from "../../components/ui";
import { usePreferences } from "../../contexts/PreferencesContext";
import { useAsync, useDebounced } from "../../hooks/useAsync";
import { categoryApi, quizApi } from "../../services/endpoints";
import type { Quiz } from "../../types";

export function QuizCard({ quiz }: { quiz: Quiz }) {
  const { t } = usePreferences();
  return (
    <Link
      to={`/quizzes/${quiz.id}`}
      className="group flex flex-col rounded-2xl border border-border bg-surface p-5 transition hover:-translate-y-0.5 hover:border-accent/60 hover:shadow-lg"
    >
      <div className="mb-3 flex items-center justify-between gap-2">
        {quiz.category_name ? <Badge tone="accent">{quiz.category_name}</Badge> : <span />}
        <span className="text-xs text-muted">{quiz.question_count ?? 0} {t("common.questions").toLowerCase()}</span>
      </div>
      <h3 className="line-clamp-2 text-lg font-semibold text-text group-hover:text-accent">{quiz.title}</h3>
      <p className="mt-1 line-clamp-2 flex-1 text-sm text-muted">{quiz.description}</p>
      <div className="mt-4 text-xs text-muted">{t("quiz.by", { name: quiz.owner.username })}</div>
    </Link>
  );
}

export default function BrowseQuizzes() {
  const { t } = usePreferences();
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("");
  const [page, setPage] = useState(1);
  const q = useDebounced(search);
  const categories = useAsync(() => categoryApi.list(), []);
  const { data, loading, error, reload } = useAsync(
    () => quizApi.list({ search: q, category, page, status: "published", page_size: 18 }),
    [q, category, page],
  );

  return (
    <div>
      <PageHeader title={t("nav.browse")} />
      <div className="mb-5 grid gap-3 sm:grid-cols-[1fr_240px]">
        <Input placeholder={t("common.search")} value={search} onChange={(e) => { setSearch(e.target.value); setPage(1); }} aria-label={t("common.search")} />
        <Select value={category} onChange={(e) => { setCategory(e.target.value); setPage(1); }} aria-label={t("common.category")}>
          <option value="">{t("common.all")}</option>
          {categories.data?.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
        </Select>
      </div>
      {loading ? (
        <Loading />
      ) : error ? (
        <ErrorState message={error} onRetry={reload} />
      ) : !data?.results.length ? (
        <EmptyState title={t("quiz.no_quizzes")} />
      ) : (
        <>
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
            {data.results.map((quiz) => <QuizCard key={quiz.id} quiz={quiz} />)}
          </div>
          <Pagination page={page} count={data.count} pageSize={18} onPage={setPage} />
        </>
      )}
    </div>
  );
}
