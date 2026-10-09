/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Identifies the build; appended to translation URLs to bust caches. */
  readonly VITE_BUILD_ID?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
