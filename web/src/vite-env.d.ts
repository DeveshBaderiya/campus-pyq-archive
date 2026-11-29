/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_BASE_PATH?: string;
  readonly VITE_STATUS_GIST_URL?: string;
  readonly VITE_PING_WORKER_URL?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
