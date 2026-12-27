import { rowsLabel } from "../../utils/rowsLabel";
import { Icons } from "./icons";
import { NODE_WIDTH } from "./nodeRegistry";

export function PipelineNode({
  node,
  outdated,
  isActive,
  onHeaderMouseDown,
  onDoubleClick,
  onPortMouseDown,
  onPortMouseUp,
}) {
  const Icon = Icons[node.icon];
  const changed =
    node.data?.appliedParams &&
    JSON.stringify(node.data.params) !== JSON.stringify(node.data.appliedParams);
  const notice = outdated
    ? "Nieaktualne: zastosuj ponownie"
    : changed
      ? "Niezastosowane zmiany"
      : null;
  return (
    <div
      style={{
        position: "absolute",
        left: node.x,
        top: node.y,
        width: NODE_WIDTH,
      }}
      className={`bg-white rounded-xl shadow-md border-2 ${
        node.data?.error
          ? "border-rose-500"
          : notice
            ? "border-amber-500"
            : isActive
            ? "border-brand-accent shadow-brand-200 shadow-xl"
            : "border-slate-200"
      } flex flex-col z-10 transition-shadow`}
      onDoubleClick={(e) => onDoubleClick(e, node)}
    >
      <div
        className={`px-4 py-2 rounded-t-lg border-b border-slate-200 flex items-center justify-between cursor-move ${node.headerColor}`}
        onMouseDown={(e) => onHeaderMouseDown(e, node.id)}
      >
        <div className="flex items-center gap-2">
          {Icon && <Icon />}
          <span className="font-semibold text-sm">{node.label}</span>
        </div>
        <Icons.Settings />
      </div>

      <div className="p-3 relative h-12 bg-white rounded-b-lg">
        <div
          className={`text-xs text-center mt-1 truncate ${
            node.data?.error ? "text-rose-600" : notice ? "text-amber-600" : "text-slate-400"
          }`}
          title={node.data?.error ?? notice ?? undefined}
        >
          {node.data?.error ??
            notice ??
            (node.data?.rowsCount != null
              ? rowsLabel(node.data.rowsCount)
              : node.type === "table_view"
                ? "2x klik, żeby zobaczyć dane"
                : "2x klik by skonfigurować")}
        </div>

        {Array.from({ length: node.inputs }).map((_, idx) => (
          <div
            key={`in-${idx}`}
            onMouseDown={(e) => onPortMouseDown(e, node.id, true, idx)}
            onMouseUp={(e) => onPortMouseUp(e, node.id, true, idx)}
            className="absolute left-[-6px] w-3 h-3 bg-white border-2 border-slate-400 rounded-full cursor-crosshair hover:scale-150 hover:border-brand-accent hover:bg-brand-100 transition-all"
            style={{
              top: node.inputs === 1 ? "50%" : `${22 + idx * 56}%`,
              transform: "translateY(-50%)",
            }}
            title={node.inputs === 2 ? ["Lewa tabela", "Prawa tabela"][idx] : "Input Port"}
          />
        ))}
        {node.inputs === 2 &&
          ["lewa", "prawa"].map((side, idx) => (
            <span
              key={side}
              className="absolute left-2 -translate-y-1/2 text-[9px] text-slate-400 pointer-events-none"
              style={{ top: `${22 + idx * 56}%` }}
            >
              {side}
            </span>
          ))}

        {Array.from({ length: node.outputs }).map((_, idx) => (
          <div
            key={`out-${idx}`}
            onMouseDown={(e) => onPortMouseDown(e, node.id, false, idx)}
            onMouseUp={(e) => onPortMouseUp(e, node.id, false, idx)}
            className="absolute right-[-6px] top-1/2 -translate-y-1/2 w-3 h-3 bg-white border-2 border-slate-400 rounded-full cursor-crosshair hover:scale-150 hover:border-brand-accent hover:bg-brand-100 transition-all"
            title="Output Port"
          />
        ))}
      </div>
    </div>
  );
}
