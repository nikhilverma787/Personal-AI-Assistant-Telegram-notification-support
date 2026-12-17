export function FeaturePlaceholder({
  title,
  phase,
  description,
}: {
  title: string;
  phase: string;
  description: string;
}) {
  return (
    <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-xs">
      <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
        {phase}
      </p>
      <h2 className="mt-1 text-xl font-semibold text-slate-900">{title}</h2>
      <p className="mt-2 text-sm text-slate-600">{description}</p>
    </section>
  );
}
