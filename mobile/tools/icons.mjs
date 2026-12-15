// The app's icons and splash images from mobile/brand/icon.svg, drawn by headless Chrome (HUB_CHROME, else
// google-chrome): the iOS app icon (1024, no alpha — the App Store refuses one), the iOS splash image, Android's legacy
// launcher PNGs (the adaptive icon itself is vector: res/drawable/ic_launcher_*.xml), the shell's logo and the store's
// icon (Play: 512).
// The PNGs are kept in git — a build does not need Chrome; run this after icon.svg changes:  node tools/icons.mjs
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const mobile = path.join(here, "..");
const icon = fs.readFileSync(path.join(mobile, "brand", "icon.svg"), "utf8");
const chrome = process.env.HUB_CHROME || "google-chrome";
const work = fs.mkdtempSync(path.join(os.tmpdir(), "hub-icons-"));

// the icon inside a shape: "square" (full bleed), "rounded" (Android's legacy square), "round" (its round one)
export function shaped(svg, shape) {
  if (shape === "square") return svg;
  const clip = shape === "round" ? '<circle cx="512" cy="512" r="512"/>' : '<rect width="1024" height="1024" rx="184"/>';
  const inner = svg.replace(/^[\s\S]*?<svg[^>]*>/, "").replace(/<\/svg>\s*$/, "");
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024"><defs><clipPath id="shape">${clip}</clipPath>` +
    `</defs><g clip-path="url(#shape)">${inner}</g></svg>`;
}

function render(svg, size, out, { opaque = false } = {}) {
  const src = path.join(work, "in.svg");
  const shot = path.join(work, "shot.png");
  fs.writeFileSync(src, svg);
  execFileSync(chrome, ["--headless=new", "--no-sandbox", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=1",
    "--default-background-color=00000000", `--window-size=${size},${size}`, `--screenshot=${shot}`, `file://${src}`],
  { stdio: "ignore" });
  fs.mkdirSync(path.dirname(out), { recursive: true });
  // the App Store refuses an icon with an alpha channel, even a fully opaque one: ffmpeg writes plain RGB
  if (opaque) execFileSync("ffmpeg", ["-loglevel", "error", "-y", "-i", shot, "-pix_fmt", "rgb24", out]);
  else fs.copyFileSync(shot, out);
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const ios = path.join(mobile, "ios", "App", "App", "Assets.xcassets");
  render(icon, 1024, path.join(ios, "AppIcon.appiconset", "AppIcon-512@2x.png"), { opaque: true });
  // the launch screen is the list's skeleton, not the icon (LaunchScreen.storyboard; its pictures: tools/skeleton.py --images)
  const res = path.join(mobile, "android", "app", "src", "main", "res");
  for (const [dpi, px] of [["mdpi", 48], ["hdpi", 72], ["xhdpi", 96], ["xxhdpi", 144], ["xxxhdpi", 192]]) {
    render(shaped(icon, "rounded"), px, path.join(res, `mipmap-${dpi}`, "ic_launcher.png"));
    render(shaped(icon, "round"), px, path.join(res, `mipmap-${dpi}`, "ic_launcher_round.png"));
  }
  render(icon, 512, path.join(mobile, "store", "play", "icon-512.png"));
  render(icon, 216, path.join(mobile, "shell", "icon.png"));   // the shell's own screens: 72 pt at 3x, rounded by CSS
  fs.rmSync(work, { recursive: true, force: true });
  console.log("icons: written");
}
