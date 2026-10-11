import { useEffect, useMemo, useState } from 'react';

import { deviceForWidth, type Device } from '../tokens';

export type DeviceChoice = Device | 'auto';

/** The device the viewport is right now, by the kit's own breakpoints. */
export function useViewportDevice(): Device {
  const [device, setDevice] = useState<Device>(() => deviceForWidth(window.innerWidth));
  useEffect(() => {
    const update = () => setDevice(deviceForWidth(window.innerWidth));
    window.addEventListener('resize', update);
    return () => window.removeEventListener('resize', update);
  }, []);
  return device;
}

/**
 * The value of a token as the browser computed it, for printing next to a sample.
 * Read while rendering: the stylesheet is loaded before the page is, and the root's
 * colours do not change afterwards.
 */
export function useTokenValue(name: string): string {
  return useMemo(() => getComputedStyle(document.documentElement).getPropertyValue(name).trim(), [name]);
}
