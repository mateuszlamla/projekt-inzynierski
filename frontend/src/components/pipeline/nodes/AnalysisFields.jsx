// Pola ustawień wspólne dla okien analiz

// options: lista tekstów albo obiektów { value, label }
export function SelectField({ label, value, options, onChange, placeholder = "Wybierz kolumnę..." }) {
  return (
    <label className="block space-y-1">
      <span className="text-sm font-semibold text-slate-700">{label}</span>
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="w-full px-3 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500 bg-white"
      >
        <option value="">{placeholder}</option>
        {options.map((option) => {
          const { value: optionValue, label: optionLabel } =
            typeof option === "string" ? { value: option, label: option } : option;
          return (
            <option key={optionValue} value={optionValue}>
              {optionLabel}
            </option>
          );
        })}
      </select>
    </label>
  );
}

// options: [{ value, label, hint }]
export function RadioField({ label, name, value, options, onChange }) {
  return (
    <fieldset className="space-y-1">
      <legend className="text-sm font-semibold text-slate-700">{label}</legend>
      {options.map((option) => (
        <label
          key={option.value}
          className="flex items-center gap-2 text-sm text-slate-700 cursor-pointer"
        >
          <input
            type="radio"
            name={name}
            checked={value === option.value}
            onChange={() => onChange(option.value)}
            className="accent-teal-600"
          />
          {option.label}
          <span className="text-xs text-slate-500">({option.hint})</span>
        </label>
      ))}
    </fieldset>
  );
}
