/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Identifies the build; appended to translation URLs to bust caches. */
  readonly VITE_BUILD_ID?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}

interface ImportMetaEnv {
  /** The name of the product; see shared/lib/brand.ts. */
  readonly VITE_APP_NAME?: string;
}

interface ImportMetaEnv {
  /** Where errors of the browser are reported; see shared/lib/errorReporting.ts. */
  readonly VITE_ERROR_REPORTING_DSN?: string;
}
