export function SandboxTerminal({ isRunning, result, onClear }) {
  const durationSec =
    result?.execution_time_ms != null
      ? (result.execution_time_ms / 1000).toFixed(2)
      : null;

  const hasError =
    result &&
    (result.timed_out || result.exit_code !== 0 || Boolean(result.stderr));

  return (
    <div className="flex flex-col h-full w-full bg-slate-950 overflow-hidden">
      {/* Pasek nagłówka terminala ze wskaźnikiem czasu */}
      <div className="bg-slate-900/80 px-4 py-1.5 text-xs font-mono text-slate-400 border-b border-slate-800 flex justify-between items-center shrink-0">
        <div className="flex items-center gap-3">
          <span className="font-semibold text-slate-300">
            TERMINAL / WYJŚCIE
          </span>

          {isRunning && (
            <span className="flex items-center gap-1.5 text-[11px] text-amber-400">
              <span className="w-2 h-2 rounded-full bg-amber-400 animate-ping" />
              Wykonywanie w kontenerze...
            </span>
          )}

          {!isRunning && result && (
            <div className="flex items-center gap-2">
              <span
                className={`text-[10px] px-2 py-0.5 rounded-full font-semibold border ${
                  hasError
                    ? "bg-red-500/15 text-red-400 border-red-500/30"
                    : "bg-emerald-500/15 text-emerald-400 border-emerald-500/30"
                }`}
              >
                {result.timed_out
                  ? "Timeout"
                  : hasError
                    ? `Błąd (kod ${result.exit_code})`
                    : "Sukces"}
              </span>
              {durationSec !== null && (
                <span className="text-[11px] text-slate-400">
                  Wykonano w{" "}
                  <strong className="text-slate-200">{durationSec} s</strong>
                </span>
              )}
            </div>
          )}
        </div>

        <button
          type="button"
          onClick={onClear}
          disabled={isRunning || !result}
          className="text-[11px] text-slate-500 hover:text-slate-300 disabled:opacity-40 cursor-pointer"
        >
          Wyczyść
        </button>
      </div>

      {/* Obszar strumieni stdout (biały) i stderr (czerwony) */}
      <div className="flex-1 p-4 font-mono text-xs overflow-auto leading-relaxed space-y-2">
        {isRunning && (
          <div className="text-slate-400 italic">
            &gt;&gt; Uruchamianie izolowanego kontenera Docker
            (python-sandbox:latest)...
          </div>
        )}

        {!isRunning && !result && (
          <div className="text-slate-500">
            [Sandbox Status]: Środowisko kontenerowe gotowe (CPU: 1.0, RAM: 512
            MB, Timeout: 8.0 s, Sieć: Odcięta).
            <br />
            Kliknij „Uruchom skrypt”, aby wykonać kod Pythona.
          </div>
        )}

        {!isRunning && result && (
          <>
            {result.stdout && (
              <pre className="text-white whitespace-pre-wrap break-words font-mono">
                {result.stdout}
              </pre>
            )}

            {result.stderr && (
              <pre className="text-red-400 bg-red-950/30 border-l-2 border-red-500 pl-3 py-2 rounded-r whitespace-pre-wrap break-words font-mono">
                {result.stderr}
              </pre>
            )}

            {!result.stdout && !result.stderr && (
              <div className="text-slate-500 italic">
                (Skrypt zakończył się pomyślnie bez wyjścia tekstowego na
                stdout)
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
}
