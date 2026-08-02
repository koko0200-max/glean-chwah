import { useEffect, useRef, useState } from "react";

/**
 * Observe an element's content box so virtualized lists (react-window) get a
 * concrete pixel width/height. Returns a ref + the live size.
 */
export function useElementSize<T extends HTMLElement>() {
  const ref = useRef<T | null>(null);
  const [size, setSize] = useState({ width: 0, height: 0 });

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const update = () =>
      setSize({ width: el.clientWidth, height: el.clientHeight });
    const ro = new ResizeObserver(update);
    ro.observe(el);
    update();
    return () => ro.disconnect();
  }, []);

  return [ref, size] as const;
}
