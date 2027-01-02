// npm install, then: npm run build. Writes static/charts.js, static/queues.js and static/copilot.js with the React they share, and static/longlist.js without it, each with the licences of everything inside it.
import { build } from 'esbuild';
import { appendFileSync, existsSync, readdirSync, readFileSync, rmSync, statSync } from 'node:fs';

const out = '../inhouse/static/lab';
for (const f of readdirSync(out)) if (/^react-[A-Z0-9]+\.js$/.test(f)) rmSync(`${out}/${f}`);   // the last build's shared part
const all = { outdir: out, bundle: true, minify: true, format: 'esm', target: 'es2022', jsx: 'automatic', define: { 'process.env.NODE_ENV': '"production"' }, legalComments: 'none', metafile: true };
const made = await Promise.all([build({ ...all, entryPoints: ['charts.jsx', 'queues.jsx', 'copilot.tsx', 'livecards.tsx'], splitting: true, chunkNames: 'react-[hash]' }), build({ ...all, entryPoints: { longlist: 'virtual/plain.ts' } })]);
for (const [file, { inputs }] of made.flatMap(m => Object.entries(m.metafile.outputs))) {
  const inside = [...new Set(Object.entries(inputs).filter(([, v]) => v.bytesInOutput).map(([f]) => f.match(/.*node_modules\/((?:@[^/]+\/)?[^/]+)/)?.[0]).filter(Boolean))].sort();
  const notes = inside.map(dir => { const p = JSON.parse(readFileSync(`${dir}/package.json`)), licence = existsSync(dir) && readdirSync(dir).find(f => /^licen[cs]e/i.test(f)); return `${p.name} ${p.version} (${p.license})\n${licence ? readFileSync(`${dir}/${licence}`, 'utf8').trim() : ''}`; });
  if (notes.length) appendFileSync(file, `\n/*\n${notes.join('\n\n').replaceAll('*/', '* /')}\n*/\n`);
  console.log(`${file}: ${Math.round(statSync(file).size / 1024)} KB, ${inside.length} packages`);
}
