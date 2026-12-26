/**
 * Wynik analizy statystycznej w postaci wspólnej dla wszystkich analiz (patrz
 * backend/app/services/analysis/common.py). Wartości są już sformatowane przez backend,
 * więc okno węzła i raport PDF pokazują dokładnie to samo.
 */
export function AnalysisResult({ title, result }) {
  return (
    <div className="space-y-4 bg-white p-4 border border-slate-200 rounded-xl shadow-sm">
      <h4 className="pb-2 border-b border-slate-100 text-xs font-bold uppercase tracking-wider text-slate-500">
        {title}
      </h4>

      <p className="p-3 bg-teal-50 border border-teal-200 rounded-lg text-sm text-teal-900">
        {result.interpretation}
      </p>

      <dl className="flex flex-wrap gap-2 text-xs">
        {result.metrics.map(({ label, value }) => (
          <div key={label} className="bg-slate-50 px-3 py-2 rounded-lg border border-slate-100">
            <dt className="text-slate-500">{label}</dt>
            <dd className="font-semibold text-slate-700">{value}</dd>
          </div>
        ))}
      </dl>

      {result.tables.map((table) => (
        <div key={table.title} className="space-y-2">
          <h5 className="text-sm font-semibold text-slate-700">{table.title}</h5>
          <div className="border border-slate-200 rounded-lg overflow-x-auto">
            <table className="w-full text-left border-collapse text-xs">
              <thead className="bg-slate-100">
                <tr>
                  {table.headers.map((header, idx) => (
                    <th
                      key={idx}
                      className={`p-2 border-b border-slate-200 font-semibold text-slate-700 whitespace-nowrap ${
                        idx > 0 ? "text-right" : ""
                      }`}
                    >
                      {header}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {table.rows.map((row, rowIdx) => (
                  <tr
                    key={rowIdx}
                    className="hover:bg-slate-50 border-b border-slate-100 last:border-0"
                  >
                    {row.map((cell, idx) => (
                      <td
                        key={idx}
                        className={`p-2 whitespace-nowrap ${
                          idx > 0
                            ? "text-right tabular-nums text-slate-600"
                            : "font-medium text-slate-700"
                        }`}
                      >
                        {cell}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ))}

      {result.warnings.length > 0 && (
        <ul className="p-3 pl-7 list-disc space-y-1 bg-amber-50 border border-amber-200 rounded-lg text-xs text-amber-900">
          {result.warnings.map((warning) => (
            <li key={warning}>{warning}</li>
          ))}
        </ul>
      )}

      <div className="border border-slate-200 rounded-lg overflow-hidden flex justify-center p-1">
        <img
          src={`data:image/png;base64,${result.image}`}
          alt={`Wykres: ${title}`}
          className="max-w-full h-auto"
        />
      </div>
    </div>
  );
}
