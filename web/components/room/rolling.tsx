"use client";

import { animate, useReducedMotion } from "motion/react";
import { useEffect, useRef, useState } from "react";

/** A figure that runs to its new value, so a change is seen and not only read. */
export function Rolling({ value, show }: { value: number; show: (n: number) => string }) {
  const [shown, setShown] = useState(value);
  const at = useRef(value);
  const calm = useReducedMotion();
  useEffect(() => {
    if (at.current === value) return;
    const run = animate(at.current, value, {
      duration: calm ? 0 : 0.9,
      ease: [0.22, 1, 0.36, 1],
      onUpdate: (n) => {
        at.current = n;
        setShown(n);
      },
      onComplete: () => {
        at.current = value;
        setShown(value);
      },
    });
    return () => run.stop();
  }, [value, calm]);
  return <>{show(shown)}</>;
}
