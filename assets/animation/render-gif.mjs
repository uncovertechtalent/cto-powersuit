// Render an animation page (for example canary-suit-up.html) to an animated GIF without a browser.
// Runs the page's own script against a tiny software canvas (fillRect, translate, clip, alpha),
// steps the clock frame by frame, writes raw RGB frames, then ffmpeg makes the GIF in two passes.
// Usage: node render-gif.mjs <page.html> <out.gif> [fps=12] [scale=3]. Paths are relative to the current folder.
// Writes <out.gif> and <out>-still.png, the last frame, for readers who prefer reduced motion.
// The page must define ANIM_END (seconds). Needs ffmpeg on the PATH. A developer tool for the README assets, untested on purpose.
import { readFileSync, writeFileSync, rmSync, mkdtempSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import vm from 'node:vm';

const [PAGE, OUT] = [process.argv[2], process.argv[3]];
const FPS = Number(process.argv[4] || 12), SCALE = Number(process.argv[5] || 3);
const W = 216, H = 270;
const buf = new Uint8Array(W * H * 3);

function makeCtx() {
  let st = { tx: 0, ty: 0, clip: [0, 0, W, H], alpha: 1 }, stack = [], fill = [0, 0, 0], path = null;
  return {
    set fillStyle(c) { const n = parseInt(c.slice(1), 16); fill = [(n >> 16) & 255, (n >> 8) & 255, n & 255]; },
    get globalAlpha() { return st.alpha; }, set globalAlpha(a) { st.alpha = a; },
    save() { stack.push({ ...st, clip: [...st.clip] }); }, restore() { st = stack.pop(); },
    translate(dx, dy) { st.tx += dx; st.ty += dy; },
    beginPath() { path = null; }, rect(x, y, w, h) { path = [x + st.tx, y + st.ty, x + st.tx + w, y + st.ty + h]; },
    clip() { const c = st.clip; st.clip = [Math.max(c[0], path[0]), Math.max(c[1], path[1]), Math.min(c[2], path[2]), Math.min(c[3], path[3])]; },
    fillRect(x, y, w, h) {
      const x0 = Math.max(st.clip[0], Math.floor(x + st.tx)), y0 = Math.max(st.clip[1], Math.floor(y + st.ty));
      const x1 = Math.min(st.clip[2], Math.ceil(x + st.tx + w)), y1 = Math.min(st.clip[3], Math.ceil(y + st.ty + h));
      const a = st.alpha;
      for (let py = y0; py < y1; py++) for (let px = x0; px < x1; px++) {
        const i = (py * W + px) * 3;
        if (a >= 1) { buf[i] = fill[0]; buf[i + 1] = fill[1]; buf[i + 2] = fill[2]; }
        else for (let k = 0; k < 3; k++) buf[i + k] = Math.round(buf[i + k] * (1 - a) + fill[k] * a);
      }
    }
  };
}

if (!PAGE || !OUT) { console.error('usage: node render-gif.mjs <page.html> <out.gif> [fps] [scale]'); process.exit(2); }
const html = readFileSync(resolve(PAGE), 'utf8');
const code = html.split('<script>')[1].split('</script>')[0] + '\n;__END = ANIM_END;';
let now = 0, rafCb = null;
const canvas = { width: W, height: H, style: {}, getContext: () => ctx, addEventListener() {} };
const ctx = makeCtx();
const sandbox = {
  document: { getElementById: () => canvas }, innerWidth: W, innerHeight: H, addEventListener() {},
  location: { search: '' }, URLSearchParams, performance: { now: () => now }, requestAnimationFrame: cb => { rafCb = cb; }
};
vm.createContext(sandbox);
vm.runInContext(code, sandbox);
const end = sandbox.__END, frames = Math.ceil(end * FPS);

try { execFileSync('ffmpeg', ['-version'], { stdio: 'ignore' }); }
catch { console.error('ffmpeg not found on the PATH; install it (for example brew install ffmpeg)'); process.exit(1); }
const dir = mkdtempSync(join(tmpdir(), 'anim-gif-'));
const raw = join(dir, 'frames.rgb'), pal = join(dir, 'palette.png');
try {
  const out = Buffer.alloc(frames * W * H * 3);
  for (let f = 0; f < frames; f++) { now = (f / FPS) * 1000; const cb = rafCb; cb(now); out.set(buf, f * W * H * 3); }
  writeFileSync(raw, out);
  const input = ['-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', `${W}x${H}`, '-r', String(FPS), '-i', raw];
  execFileSync('ffmpeg', ['-y', '-loglevel', 'error', ...input, '-vf', 'palettegen=stats_mode=full:max_colors=256:reserve_transparent=0', pal]);
  execFileSync('ffmpeg', ['-y', '-loglevel', 'error', ...input, '-i', pal, '-lavfi',
    `[0:v]scale=${W * SCALE}:${H * SCALE}:flags=neighbor[s];[s][1:v]paletteuse=dither=none:diff_mode=rectangle`,
    '-loop', '0', resolve(OUT)]);
  execFileSync('ffmpeg', ['-y', '-loglevel', 'error', '-sseof', '-0.5', '-i', resolve(OUT), '-frames:v', '1', '-update', '1',
    resolve(OUT).replace(/\.gif$/i, '-still.png')]);
} finally {
  rmSync(dir, { recursive: true, force: true });
}
console.log(`frames ${frames} at ${FPS} fps, ${end.toFixed(1)} s, ${W * SCALE}x${H * SCALE}`);
