import { useState } from "react";

/**
 * Uruchamianie analizy w oknie węzła: stan ładowania, błąd i wynik. Po udanym obliczeniu
 * zapisuje w węźle wynik oraz żądanie, z którego węzeł raportu przelicza tę sekcję.
 */
export function useAnalysisRun(node, updateNodeData, apiCall) {
  const [result, setResult] = useState(node.data?.result || null);
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState(null);

  const run = async (request) => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const data = await apiCall(request);
      setResult(data);
      updateNodeData?.(node.id, { result: data, request });
    } catch (error) {
      console.error("Błąd obliczania analizy:", error);
      setErrorMsg(error.message || "Wystąpił błąd podczas komunikacji z serwerem.");
    } finally {
      setLoading(false);
    }
  };

  return { result, loading, errorMsg, setErrorMsg, run };
}
