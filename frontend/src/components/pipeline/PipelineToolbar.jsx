import { useState } from "react";
import { datasetApi } from "../../api/datasets";
import { savedPipelinesApi } from "../../api/savedPipelines";
import { usePipelineStore } from "../../store/usePipelineStore";
import { refreshNodes, toGraph } from "../../utils/pipelineGraph";
import { Icons } from "./icons";

const buttonClass =
  "text-xs bg-white border border-slate-300 rounded-lg px-3 py-1.5 shadow hover:bg-slate-100 cursor-pointer disabled:opacity-40 disabled:cursor-default";

function Dialog({ title, onClose, children }) {
  return (
    <div className="absolute inset-0 bg-slate-900/40 z-40 flex items-center justify-center p-4">
      <div
        role="dialog"
        aria-label={title}
        onKeyDown={(e) => e.key === "Escape" && onClose()}
        className="w-[440px] max-w-full max-h-full flex flex-col bg-white border border-slate-200 rounded-2xl shadow-2xl p-5 space-y-3"
      >
        <div className="flex items-center justify-between">
          <h3 className="font-bold text-slate-700">{title}</h3>
          <button onClick={onClose} aria-label="Zamknij" className="p-1 rounded-md hover:bg-slate-100 cursor-pointer">
            <Icons.X />
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}

function NameForm({ initialName, busy, onSubmit }) {
  const [name, setName] = useState(initialName);
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        if (name.trim()) onSubmit(name.trim());
      }}
      className="space-y-3"
    >
      <input
        autoFocus
        value={name}
        maxLength={120}
        onChange={(e) => setName(e.target.value)}
        placeholder="Nazwa potoku"
        aria-label="Nazwa potoku"
        className="w-full px-3 py-2 border border-slate-300 rounded-lg bg-white text-sm focus:outline-none focus:ring-2 focus:ring-brand-accent"
      />
      <button
        type="submit"
        disabled={busy || !name.trim()}
        className="w-full bg-brand-accent hover:bg-brand-accent-hover text-on-brand text-sm font-medium py-2 rounded-lg cursor-pointer disabled:opacity-60"
      >
        Zapisz
      </button>
    </form>
  );
}

/** Zapisywanie i otwieranie potoków; leży nad planszą. */
export function PipelineToolbar() {
  const savedId = usePipelineStore((s) => s.savedId);
  const savedName = usePipelineStore((s) => s.savedName);
  const dirty = usePipelineStore((s) => s.dirty);
  const empty = usePipelineStore((s) => s.nodes.length === 0);
  // null, "name" (okno nazwy) albo "open" (lista zapisanych)
  const [dialog, setDialog] = useState(null);
  const [saved, setSaved] = useState(null);
  const [busy, setBusy] = useState(false);
  const [errorMsg, setErrorMsg] = useState(null);

  const unsaved = dirty && !empty;
  const mayDiscard = () =>
    !unsaved || window.confirm("Niezapisane zmiany na planszy przepadną. Kontynuować?");

  const close = () => {
    setDialog(null);
    setErrorMsg(null);
  };

  const run = async (action) => {
    setBusy(true);
    setErrorMsg(null);
    try {
      await action();
    } catch (error) {
      setErrorMsg(typeof error.message === "string" ? error.message : "Operacja się nie udała");
    } finally {
      setBusy(false);
    }
  };

  // Bez id powstaje nowy zapis
  const save = (name, id) =>
    run(async () => {
      const state = usePipelineStore.getState();
      const graph = toGraph(state);
      const pipeline = id
        ? await savedPipelinesApi.update(id, name, graph)
        : await savedPipelinesApi.create(name, graph);
      usePipelineStore.getState().markSaved(pipeline, state);
      setDialog(null);
    });

  const showSaved = () => {
    setDialog("open");
    setSaved(null);
    run(async () => setSaved(await savedPipelinesApi.list()));
  };

  const open = (id) => {
    if (!mayDiscard()) return;
    run(async () => {
      const pipeline = await savedPipelinesApi.get(id);
      const { datasets } = await datasetApi.listDatasets();
      usePipelineStore.getState().loadPipeline({
        ...pipeline,
        graph: { ...pipeline.graph, nodes: refreshNodes(pipeline.graph.nodes, datasets) },
      });
      setDialog(null);
    });
  };

  const remove = ({ id, name }) => {
    if (!window.confirm(`Usunąć zapisany potok „${name}”?`)) return;
    run(async () => {
      await savedPipelinesApi.remove(id);
      usePipelineStore.getState().forgetSaved(id);
      setSaved(await savedPipelinesApi.list());
    });
  };

  const startNew = () => {
    if (mayDiscard()) usePipelineStore.getState().clearPipeline();
  };

  return (
    <>
      <div className="absolute top-3 right-3 z-20 flex items-center gap-2">
        {(savedName || unsaved) && (
          <span className="text-xs text-slate-600 bg-white/80 rounded-lg px-2 py-1 max-w-60 truncate">
            {savedName ?? "Bez nazwy"}
            {unsaved && <span className="text-amber-600"> • niezapisane</span>}
          </span>
        )}
        <button
          onClick={() => (savedId ? save(savedName, savedId) : setDialog("name"))}
          disabled={busy || empty || (savedId && !dirty)}
          className={buttonClass}
        >
          Zapisz
        </button>
        {savedId && (
          <button onClick={() => setDialog("name")} disabled={busy || empty} className={buttonClass}>
            Zapisz jako
          </button>
        )}
        <button onClick={showSaved} disabled={busy} className={buttonClass}>
          Otwórz
        </button>
        <button onClick={startNew} disabled={busy || (empty && !savedId)} className={buttonClass}>
          Nowy
        </button>
      </div>

      {errorMsg && !dialog && (
        <p role="alert" className="absolute top-14 right-3 z-20 text-xs text-rose-600 bg-white border border-rose-300 rounded-lg px-3 py-1.5 shadow">
          {errorMsg}
        </p>
      )}

      {dialog === "name" && (
        <Dialog title={savedId ? "Zapisz jako nowy potok" : "Zapisz potok"} onClose={close}>
          <NameForm
            initialName={savedName ? `${savedName} (kopia)` : ""}
            busy={busy}
            onSubmit={(name) => save(name)}
          />
          {errorMsg && <p className="text-xs text-rose-600">{errorMsg}</p>}
        </Dialog>
      )}

      {dialog === "open" && (
        <Dialog title="Otwórz potok" onClose={close}>
          {errorMsg && <p className="text-xs text-rose-600">{errorMsg}</p>}
          {!saved && !errorMsg && <p className="text-xs text-slate-500">Wczytywanie...</p>}
          {saved?.length === 0 && <p className="text-xs text-slate-500">Nie ma jeszcze zapisanych potoków.</p>}
          <ul className="overflow-y-auto divide-y divide-slate-200">
            {saved?.map((item) => (
              <li key={item.id} className="flex items-center gap-2 py-2">
                <button
                  onClick={() => open(item.id)}
                  disabled={busy}
                  className="flex-1 min-w-0 text-left rounded-md px-2 py-1 hover:bg-slate-100 cursor-pointer"
                >
                  <span className="block text-sm font-medium text-slate-700 truncate">{item.name}</span>
                  <span className="block text-[11px] text-slate-500">
                    {new Date(item.updated_at).toLocaleString("pl-PL")}
                  </span>
                </button>
                <button onClick={() => remove(item)} disabled={busy} className="text-xs text-rose-600 hover:underline cursor-pointer">
                  Usuń
                </button>
              </li>
            ))}
          </ul>
        </Dialog>
      )}
    </>
  );
}
