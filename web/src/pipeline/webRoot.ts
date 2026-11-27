import path from 'node:path';
import { fileURLToPath } from 'node:url';

/** Explicit module-relative root of the `web/` package directory. */
export const WEB_ROOT_DIR = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
