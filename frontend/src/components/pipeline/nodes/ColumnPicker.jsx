/**
 * Wybór wielu kolumn. `selected` równe null oznacza wszystkie kolumny z listy `columns`.
 */
export function ColumnPicker({ label, columns, selected, onChange }) {
  const isSelected = (col) => selected === null || selected.includes(col);

  const toggleColumn = (col) => {
    const next = columns.filter((c) => (c === col ? !isSelected(c) : isSelected(c)));
    onChange(next.length === columns.length ? null : next);
  };

  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between">
        <span className="text-sm font-semibold text-slate-700">{label}</span>
        <div className="flex gap-3 text-xs">
          <button
            onClick={() => onChange(null)}
            className="text-teal-700 hover:underline cursor-pointer"
          >
            Zaznacz wszystkie
          </button>
          <button
            onClick={() => onChange([])}
            className="text-slate-500 hover:underline cursor-pointer"
          >
            Odznacz wszystkie
          </button>
        </div>
      </div>
      <div className="flex flex-wrap gap-2 p-3 bg-white border border-slate-200 rounded-lg max-h-32 overflow-y-auto">
        {columns.map((col) => (
          <label
            key={col}
            className={`flex items-center gap-1.5 px-2.5 py-1 text-xs rounded-full border cursor-pointer transition-colors ${
              isSelected(col)
                ? "bg-teal-50 border-teal-300 text-teal-800"
                : "bg-white border-slate-200 text-slate-500"
            }`}
          >
            <input
              type="checkbox"
              checked={isSelected(col)}
              onChange={() => toggleColumn(col)}
              className="accent-teal-600"
            />
            {col}
          </label>
        ))}
      </div>
    </div>
  );
}
