// Loads data when the inputs change; a newer load cancels the older one.
import { useCallback, useEffect, useRef, useState } from "react";

export function useRequest(load, deps) {
  const [state, setState] = useState({ data: null, error: null, loading: true });
  const [tick, setTick] = useState(0);
  const loadRef = useRef(load);
  loadRef.current = load;

  useEffect(() => {
    const controller = new AbortController();
    setState((old) => ({ ...old, error: null, loading: true }));
    Promise.resolve()
      .then(() => loadRef.current({ signal: controller.signal }))
      .then(
        (data) => {
          if (!controller.signal.aborted) setState({ data, error: null, loading: false });
        },
        (error) => {
          if (!controller.signal.aborted) setState((old) => ({ ...old, error, loading: false }));
        },
      );
    return () => controller.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...(deps ?? []), tick]);

  const reload = useCallback(() => setTick((n) => n + 1), []);
  return { ...state, reload };
}
