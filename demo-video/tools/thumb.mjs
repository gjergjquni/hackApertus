import {bundle} from '@remotion/bundler';
import {renderStill, selectComposition} from '@remotion/renderer';
import path from 'node:path';
const serveUrl = await bundle({entryPoint: path.resolve('src/index.ts')});
const browserExecutable = '/opt/pw-browsers/chromium_headless_shell-1243/chrome-headless-shell-linux64/chrome-headless-shell';
const inputProps = {withAudio: false};
const composition = await selectComposition({serveUrl, id: 'Demo', inputProps, browserExecutable});
for (const fr of [3420, 2520]) await renderStill({composition, serveUrl, frame: fr, output: `output/thumb_${fr}.png`, inputProps, browserExecutable, scale: 2/3});
