// The window's loading screen as pixels, for the device test (android.e2e.mjs): whether it is on the screen, and whether
// its words (the hub's name and what it waits for) are. Read from a raw screen capture (`adb exec-out screencap`), which
// a slow stand takes sooner than a uiautomator dump (3–4 s there): the first seconds of a wait get looked at.

// LoadingView's ink of the hub's name, light and dark; the plates, their ground and the sweep are far from both
const INK = { light: [0x1c, 0x1c, 0x1e], dark: [0xee, 0xee, 0xf0] };
const NEAR = 48;   // per channel: the core of the name's letters, not their soft edges
const ENOUGH = 40; // pixels: a 22 sp bold name has hundreds, a stray one is not words

/** A raw capture: width, height and format (1: RGBA_8888, 2: RGBX_8888 — the same bytes, the fourth unused) as
 *  little-endian words, a colour space word on newer systems, then the pixels. */
export function frame(buf) {
  if (buf.length < 12) throw new Error(`not a raw screen capture: ${buf.length} bytes, less than its header (did screencap fail?)`);
  const w = buf.readUInt32LE(0), h = buf.readUInt32LE(4), format = buf.readUInt32LE(8);
  const head = buf.length - w * h * 4;
  if (w === 0 || h === 0 || (head !== 12 && head !== 16)) throw new Error(`not a raw screen capture: ${buf.length} bytes for ${w}x${h}`);
  if (format !== 1 && format !== 2) throw new Error(`a screen capture of format ${format}, not RGBA_8888 or RGBX_8888`);
  return { w, h, px: buf.subarray(head) };
}

/** Pixels of the words' ink in the screen's middle band (the words stand at its centre; the system bars' icons, at its
 *  edges, are left out). Dark or light by the band itself. */
export function ink(f) {
  const top = Math.floor(f.h * 0.3), bottom = Math.floor(f.h * 0.7);
  let sum = 0, n = 0;
  for (let y = top; y < bottom; y += 16) for (let x = 0; x < f.w; x += 16) { const i = (y * f.w + x) * 4; sum += f.px[i] + f.px[i + 1] + f.px[i + 2]; n++; }
  const c = sum / n / 3 < 128 ? INK.dark : INK.light;
  let count = 0;
  for (let y = top; y < bottom; y++) {
    for (let x = 0; x < f.w; x++) {
      const i = (y * f.w + x) * 4;
      if (Math.abs(f.px[i] - c[0]) <= NEAR && Math.abs(f.px[i + 1] - c[1]) <= NEAR && Math.abs(f.px[i + 2] - c[2]) <= NEAR) count++;
    }
  }
  return count;
}

/** The words are on the screen. */
export const words = (f) => ink(f) >= ENOUGH;

// the skeleton's ground and plates (shell/skeleton.json: a plate is 6% black over the light ground, 8% white over the
// dark); the shell's own list stands on another ground (#fff, #1c1c1f on Android)
const SKELETON = { light: { ground: [241, 241, 243], plate: [227, 227, 229] }, dark: { ground: [18, 18, 20], plate: [37, 37, 39] } };
const near = (px, i, c, d) => Math.abs(px[i] - c[0]) <= d && Math.abs(px[i + 1] - c[1]) <= d && Math.abs(px[i + 2] - c[2]) <= d;

/** The window's loading screen is on the screen: the middle band is mostly the skeleton's ground, with its plates on it
 *  (not the shell's list, not a blank or black frame). */
export function loading(f) {
  const top = Math.floor(f.h * 0.3), bottom = Math.floor(f.h * 0.7);
  for (const s of [SKELETON.light, SKELETON.dark]) {
    let n = 0, ground = 0, plate = 0;
    for (let y = top; y < bottom; y += 4) for (let x = 0; x < f.w; x += 4) {
      const i = (y * f.w + x) * 4;
      n++;
      if (near(f.px, i, s.ground, 3)) ground++;
      else if (near(f.px, i, s.plate, 4)) plate++;
    }
    if (ground >= n * 0.4 && plate >= n * 0.02) return true;
  }
  return false;
}
