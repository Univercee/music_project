import { createContext, useContext, type ReactNode } from 'react';

import type { NotationRenderer } from './renderer';

export type RendererLoader = () => Promise<NotationRenderer>;

let cached: Promise<NotationRenderer> | null = null;

/** Loads the VexFlow adapter in its own chunk, once. */
const loadVexflow: RendererLoader = () => {
  cached ??= import('./vexflowRenderer').then(async ({ vexflowRenderer }) => {
    await vexflowRenderer.ready();
    return vexflowRenderer;
  });
  return cached;
};

const LoaderContext = createContext<RendererLoader>(loadVexflow);

/** Overrides the renderer for a subtree. Tests use it to supply a fake. */
export function NotationProvider({
  loader,
  children,
}: {
  loader: RendererLoader;
  children: ReactNode;
}) {
  return <LoaderContext value={loader}>{children}</LoaderContext>;
}

export function useRendererLoader(): RendererLoader {
  return useContext(LoaderContext);
}
