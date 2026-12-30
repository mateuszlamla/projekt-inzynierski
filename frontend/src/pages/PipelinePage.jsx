import { useState, useRef, useEffect } from "react";
import { datasetApi } from "../api/datasets";
import { ConnectionLines } from "../components/pipeline/ConnectionLines";
import { Icons } from "../components/pipeline/icons";
import { NodePalette } from "../components/pipeline/NodePalette";
import { NodeSettingsModal } from "../components/pipeline/NodeSettingsModal";
import { NODE_WIDTH } from "../components/pipeline/nodeRegistry";
import { PipelineNode } from "../components/pipeline/PipelineNode";
import { PipelineToolbar } from "../components/pipeline/PipelineToolbar";
import { dropOutdatedResults, isOutdated } from "../hooks/useUpstreamDataset";
import { MAX_ZOOM, MIN_ZOOM, usePipelineStore } from "../store/usePipelineStore";
import { refreshNodes } from "../utils/pipelineGraph";

const ZOOM_STEP = 0.25;

export default function PipelinePage() {
  const {
    nodes,
    edges,
    addNode,
    updateNodePosition,
    updateNodeData,
    deleteNode,
    addEdge,
    deleteEdge,
    pan,
    panBy,
    setPan,
    zoom,
    zoomBy,
  } = usePipelineStore();

  const [draggingNode, setDraggingNode] = useState(null);
  const [connecting, setConnecting] = useState(null);
  const [mousePos, setMousePos] = useState({ x: 0, y: 0 });
  const [panning, setPanning] = useState(false);
  const [activeModalNodeId, setActiveModalNodeId] = useState(null);

  const activeModalNode = nodes.find((n) => n.id === activeModalNodeId) || null;

  const canvasRef = useRef(null);
  const worldRef = useRef(null);
  const lastPointer = useRef({ x: 0, y: 0 });

  // Pozycja kursora we współrzędnych planszy, czyli z uwzględnieniem przesunięcia i skali
  const toCanvas = (e) => {
    const rect = canvasRef.current.getBoundingClientRect();
    return {
      x: (e.clientX - rect.left - pan.x) / zoom,
      y: (e.clientY - rect.top - pan.y) / zoom,
    };
  };

  const zoomFromCenter = (step) => {
    const { width, height } = canvasRef.current.getBoundingClientRect();
    zoomBy(step, { x: width / 2, y: height / 2 });
  };

  // Przeciągnięcie pustego tła (albo środkowym przyciskiem) przesuwa planszę
  const handleCanvasMouseDown = (e) => {
    const onBackground = e.target === canvasRef.current || e.target === worldRef.current;
    if (!(e.button === 1 || (e.button === 0 && onBackground))) return;
    e.preventDefault();
    lastPointer.current = { x: e.clientX, y: e.clientY };
    setPanning(true);
  };

  const handleWheel = (e) => {
    // Shift + kółko przewija w poziomie
    const sideways = e.shiftKey && !e.deltaX;
    panBy(sideways ? -e.deltaY : -e.deltaX, sideways ? 0 : -e.deltaY);
  };

  // Pokazuje węzły od lewego górnego rogu, gdy zgubią się poza ekranem
  const showAllNodes = () => {
    if (nodes.length === 0) return setPan({ x: 0, y: 0 });
    setPan({
      x: 40 - Math.min(...nodes.map((n) => n.x)) * zoom,
      y: 40 - Math.min(...nodes.map((n) => n.y)) * zoom,
    });
  };

  // Szkic przywrócony po odświeżeniu może wskazywać na dane, których serwer już nie ma
  useEffect(() => {
    datasetApi
      .listDatasets()
      .then(({ datasets }) => {
        const { nodes: current, setNodes } = usePipelineStore.getState();
        const next = refreshNodes(current, datasets);
        if (next !== current) setNodes(next);
      })
      // Bez serwera szkic zostaje bez zmian; błąd zapisał już klient HTTP
      .catch(() => {});
  }, []);

  // Po zmianie pliku lub połączeń stare wykresy i analizy nie mogą trafić do raportu
  useEffect(() => {
    const current = dropOutdatedResults(nodes, edges);
    if (current !== nodes) usePipelineStore.setState({ nodes: current });
  }, [nodes, edges]);

  useEffect(() => {
    const handleMouseMove = (e) => {
      if (!canvasRef.current) return;
      const rect = canvasRef.current.getBoundingClientRect();
      setMousePos({
        x: (e.clientX - rect.left - pan.x) / zoom,
        y: (e.clientY - rect.top - pan.y) / zoom,
      });

      if (panning) {
        panBy(e.clientX - lastPointer.current.x, e.clientY - lastPointer.current.y);
        lastPointer.current = { x: e.clientX, y: e.clientY };
      }

      if (draggingNode) {
        updateNodePosition(
          draggingNode.id,
          e.clientX / zoom - draggingNode.offsetX,
          e.clientY / zoom - draggingNode.offsetY,
        );
      }
    };

    const handleMouseUp = () => {
      setDraggingNode(null);
      setConnecting(null);
      setPanning(false);
    };

    window.addEventListener("mousemove", handleMouseMove);
    window.addEventListener("mouseup", handleMouseUp);
    return () => {
      window.removeEventListener("mousemove", handleMouseMove);
      window.removeEventListener("mouseup", handleMouseUp);
    };
  }, [draggingNode, updateNodePosition, panning, panBy, pan, zoom]);

  const handleCanvasDragOver = (e) => {
    e.preventDefault();
    e.dataTransfer.dropEffect = "copy";
  };

  const handleCanvasDrop = (e) => {
    e.preventDefault();
    const dataString = e.dataTransfer.getData("application/json");
    if (!dataString) return;

    const tool = JSON.parse(dataString);
    const point = toCanvas(e);

    const newNode = {
      ...tool,
      id: `node${Date.now()}`,
      x: point.x - NODE_WIDTH / 2,
      y: point.y - 40,
      config: {},
    };

    addNode(newNode);
  };

  const handleNodeMouseDown = (e, nodeId) => {
    e.stopPropagation();
    const node = nodes.find((n) => n.id === nodeId);
    if (!node) return;

    setDraggingNode({
      id: nodeId,
      offsetX: e.clientX / zoom - node.x,
      offsetY: e.clientY / zoom - node.y,
    });
  };

  const handleDoubleClick = (e, node) => {
    e.stopPropagation();
    setActiveModalNodeId(node.id);
  };

  const handleDeleteNode = (nodeId) => {
    deleteNode(nodeId);
    setActiveModalNodeId(null);
  };

  const startConnection = (e, nodeId, isInput, portIndex) => {
    e.stopPropagation();
    setConnecting({ nodeId, isInput, portIndex, ...toCanvas(e) });
  };

  const finishConnection = (e, nodeId, isInput, portIndex) => {
    e.stopPropagation();
    if (!connecting) return;
    if (connecting.nodeId === nodeId || connecting.isInput === isInput) {
      setConnecting(null);
      return;
    }

    const source = connecting.isInput ? nodeId : connecting.nodeId;
    const target = connecting.isInput ? connecting.nodeId : nodeId;

    const targetPort = connecting.isInput ? connecting.portIndex : portIndex;
    addEdge({ id: `edge_${source}_${target}_${targetPort}`, source, target, targetPort });
    setConnecting(null);
  };

  return (
    <div className="flex h-full w-full bg-page font-sans text-slate-800 overflow-hidden select-none">
      {/* PANEL BOCZNY (TOOLBOX) */}
      <NodePalette nodesCount={nodes.length} edgesCount={edges.length} />

      {/* OBSZAR ROBOCZY (CANVAS) */}
      <div className="relative flex-1 h-full min-w-0">
        <PipelineToolbar />
        <div
          ref={canvasRef}
          onDragOver={handleCanvasDragOver}
          onDrop={handleCanvasDrop}
          onMouseDown={handleCanvasMouseDown}
          onWheel={handleWheel}
          className={`h-full w-full relative overflow-hidden bg-slate-50 ${
            panning ? "cursor-grabbing" : "cursor-grab"
          }`}
          style={{
            backgroundImage: "radial-gradient(var(--color-canvas-dot) 1.2px, transparent 1.2px)",
            backgroundSize: `${24 * zoom}px ${24 * zoom}px`,
            backgroundPosition: `${pan.x}px ${pan.y}px`,
          }}
        >
          {nodes.length === 0 && (
            <div className="absolute inset-0 flex items-center justify-center pointer-events-none">
              <div className="text-center p-8 border-2 border-dashed border-slate-300 rounded-2xl max-w-md bg-white/60 backdrop-blur-xs">
                <div className="w-12 h-12 bg-brand-100 text-brand-600 rounded-full flex items-center justify-center mx-auto mb-3">
                  <Icons.Combine />
                </div>
                <h3 className="font-bold text-slate-700 text-base">
                  Pusty potok przetwarzania
                </h3>
                <p className="text-xs text-slate-500 mt-1">
                  Przeciągnij węzeł z lewego panelu (np.{" "}
                  <strong>Import CSV</strong>), a następnie połącz go z{" "}
                  <strong>Wykres słupkowy</strong>.
                </p>
              </div>
            </div>
          )}

          <div
            ref={worldRef}
            className="absolute inset-0 origin-top-left"
            style={{ transform: `translate(${pan.x}px, ${pan.y}px) scale(${zoom})` }}
          >
            <ConnectionLines
              nodes={nodes}
              edges={edges}
              connecting={connecting}
              mousePos={mousePos}
              onEdgeClick={(edgeId) => deleteEdge(edgeId)}
            />

            {nodes.map((node) => (
              <PipelineNode
                key={node.id}
                node={node}
                outdated={isOutdated(node, nodes, edges)}
                isActive={activeModalNode === node.id}
                onHeaderMouseDown={handleNodeMouseDown}
                onDoubleClick={handleDoubleClick}
                onPortMouseDown={startConnection}
                onPortMouseUp={finishConnection}
              />
            ))}
          </div>

          <div className="absolute bottom-3 right-3 z-20 flex items-end gap-2">
            {(pan.x !== 0 || pan.y !== 0) && (
              <button
                onClick={showAllNodes}
                className="text-xs bg-white border border-slate-300 rounded-lg px-3 py-1.5 shadow hover:bg-slate-100 cursor-pointer"
              >
                Pokaż węzły
              </button>
            )}
            <div className="flex flex-col bg-white border border-slate-300 rounded-lg shadow overflow-hidden divide-y divide-slate-300">
              {[
                { label: "Powiększ", Icon: Icons.Plus, step: ZOOM_STEP, disabled: zoom >= MAX_ZOOM },
                { label: "Pomniejsz", Icon: Icons.Minus, step: -ZOOM_STEP, disabled: zoom <= MIN_ZOOM },
              ].map(({ label, Icon, step, disabled }) => (
                <button
                  key={label}
                  onClick={() => zoomFromCenter(step)}
                  disabled={disabled}
                  title={label}
                  aria-label={label}
                  className="p-2 hover:bg-slate-100 cursor-pointer disabled:opacity-40 disabled:cursor-default"
                >
                  <Icon />
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>

      {/* MODAL USTAWIEŃ WĘZŁA */}
      {activeModalNode && (
        <NodeSettingsModal
          key={activeModalNode.id}
          node={activeModalNode}
          nodes={nodes}
          edges={edges}
          updateNodeData={updateNodeData}
          onClose={() => setActiveModalNodeId(null)}
          onDelete={handleDeleteNode}
        />
      )}
    </div>
  );
}
