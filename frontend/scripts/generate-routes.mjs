// Generates src/routeTree.gen.ts without starting Vite.
//
// The route tree is produced by the TanStack Router plugin during dev/build and
// is gitignored, so a clean checkout has no file for `npm test` or `tsc` to
// import. This script runs the same generator directly, using the plugin's own
// config helper so the output matches what the Vite plugin would write.
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

import { Generator } from '@tanstack/router-generator';
import { getConfig } from '@tanstack/router-plugin';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const config = getConfig({ target: 'react', autoCodeSplitting: true }, root);
const generator = new Generator({ config, root });

await generator.run();
console.log('routeTree.gen.ts generated.');
