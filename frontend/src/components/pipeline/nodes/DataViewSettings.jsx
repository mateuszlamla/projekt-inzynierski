import { useUpstreamDataset } from "../../../hooks/useUpstreamDataset";
import { DataTable } from "../../common/DataTable";

export function DataViewSettings({ node, connections, nodes }) {
  const { fileId } = useUpstreamDataset(node, nodes, connections);

  if (!fileId) {
    return (
      <div className="p-4 bg-red-50 text-red-600 rounded-lg border border-red-200 text-sm">
        Najpierw podłącz wejście tego węzła do węzła z załadowanymi danymi.
      </div>
    );
  }
  return <DataTable key={fileId} fileId={fileId} />;
}
