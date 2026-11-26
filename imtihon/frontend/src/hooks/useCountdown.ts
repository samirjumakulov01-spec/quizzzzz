import { useEffect, useRef, useState } from "react";

/**
 * Countdown to a server deadline. ``serverNow`` (ISO) lets us correct for
 * clock skew between the browser and the server. The server remains the
 * authority: this is display only.
 */
export function useCountdown(deadline: string | null | undefined, serverNow?: string | null, remainingSeconds?: number) {
  const offset = useRef(0);
  const target = useRef<number | null>(null);
  const [left, setLeft] = useState(0);

  useEffect(() => {
    if (remainingSeconds !== undefined) {
      target.current = Date.now() + remainingSeconds * 1000;
      offset.current = 0;
    } else if (deadline) {
      offset.current = serverNow ? new Date(serverNow).getTime() - Date.now() : 0;
      target.current = new Date(deadline).getTime();
    } else {
      target.current = null;
    }
    const tick = () => {
      if (target.current === null) return setLeft(0);
      setLeft(Math.max(0, (target.current - (Date.now() + offset.current)) / 1000));
    };
    tick();
    const id = window.setInterval(tick, 200);
    return () => window.clearInterval(id);
  }, [deadline, serverNow, remainingSeconds]);

  return left;
}
