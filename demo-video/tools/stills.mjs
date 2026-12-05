// Render preview stills at given frames (one bundle): node tools/stills.mjs out_dir 30 120 ...
import {bundle} from '@remotion/bundler';
import {renderStill, selectComposition} from '@remotion/renderer';
import path from 'node:path';
const [out, ...frames] = process.argv.slice(2);
const serveUrl = await bundle({entryPoint: path.resolve('src/index.ts')});
const browserExecutable = '/opt/pw-browsers/chromium_headless_shell-1243/chrome-headless-shell-linux64/chrome-headless-shell';
const inputProps = {withAudio: false};
const composition = await selectComposition({serveUrl, id: 'Demo', inputProps, browserExecutable});
for (const fr of frames) {
  await renderStill({composition, serveUrl, frame: Number(fr), output: `${out}/f${String(fr).padStart(4, '0')}.png`, inputProps, browserExecutable, scale: 0.5});
  console.log('rendered', fr);
}
