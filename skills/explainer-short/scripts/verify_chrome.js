// node verify_chrome.js: exit 0 only if Puppeteer's Chrome actually launches.
// Puppeteer's extract-zip step can report success after writing a few hundred KB of a ~300 MB
// browser (seen on Node 26, macOS arm64). npm install then looks fine and the first render
// dies in dlopen. If launch fails, re-extract the cached zip with system unzip, downloading
// the zip first when Puppeteer already deleted it.
const {spawnSync} = require('child_process');
const fs = require('fs');
const os = require('os');
const path = require('path');

const MIN_ZIP = 50 * 1024 * 1024;
const FOLDER = {mac_arm: 'mac-arm64', mac: 'mac-x64', linux: 'linux64', linux_arm: 'linux64', win32: 'win32', win64: 'win64'};

function currentPlatform() {
  if (process.platform === 'darwin') return process.arch === 'arm64' ? 'mac_arm' : 'mac';
  if (process.platform === 'win32') return process.arch === 'x64' || process.arch === 'arm64' ? 'win64' : 'win32';
  return process.arch === 'arm64' ? 'linux_arm' : 'linux';
}

function cacheDir() {
  return process.env.PUPPETEER_CACHE_DIR || path.join(os.homedir(), '.cache', 'puppeteer');
}

function parseZip(zip) {
  const m = path.basename(zip).match(/^(\d+\.\d+\.\d+\.\d+)-chrome-(mac-arm64|mac-x64|linux64|win64|win32)\.zip$/);
  return m ? {buildId: m[1], folder: m[2]} : null;
}

function destFor(platform, buildId, browserRoot) {
  return path.join(browserRoot, `${platform}-${buildId}`);
}

function installDirFromExe(exe) {
  let dir = path.dirname(exe);
  for (let i = 0; i < 8; i++) {
    if (/^(mac_arm|mac|linux_arm|linux|win32|win64)-\d+\.\d+\.\d+\.\d+$/.test(path.basename(dir))) return dir;
    const parent = path.dirname(dir);
    if (parent === dir) break;
    dir = parent;
  }
  return null;
}

function chromeBuildId() {
  const rel = path.join('puppeteer-core', 'lib', 'cjs', 'puppeteer', 'revisions.js');
  const rev = require(require.resolve(rel, {paths: [path.join(__dirname, '..')]}));
  if (!rev.PUPPETEER_REVISIONS || !rev.PUPPETEER_REVISIONS.chrome) throw new Error('puppeteer-core has no Chrome build id');
  return rev.PUPPETEER_REVISIONS.chrome;
}

function walkZips(dir, out = []) {
  if (!fs.existsSync(dir)) return out;
  for (const name of fs.readdirSync(dir)) {
    const p = path.join(dir, name);
    let st;
    try { st = fs.statSync(p); } catch { continue; }
    if (st.isDirectory()) walkZips(p, out);
    else if (name.endsWith('.zip')) out.push(p);
  }
  return out;
}

function dirSize(dir) {
  if (!fs.existsSync(dir)) return 0;
  let n = 0;
  for (const name of fs.readdirSync(dir)) {
    const p = path.join(dir, name);
    let st;
    try { st = fs.statSync(p); } catch { continue; }
    n += st.isDirectory() ? dirSize(p) : st.size;
  }
  return n;
}

function need(cmd) {
  const r = spawnSync(cmd, ['-v'], {stdio: 'ignore'});
  if (r.error) throw new Error(`${cmd} is not installed. Install it and re-run setup.sh.`);
}

function unzip(zip, dest) {
  need('unzip');
  fs.rmSync(dest, {recursive: true, force: true});
  fs.mkdirSync(dest, {recursive: true});
  const r = spawnSync('unzip', ['-o', '-q', zip, '-d', dest], {stdio: 'inherit'});
  if (r.status !== 0) throw new Error(`unzip failed (${r.status}) for ${zip}`);
}

function download(url, dest) {
  need('curl');
  fs.mkdirSync(path.dirname(dest), {recursive: true});
  const r = spawnSync('curl', ['-fL', '--retry', '3', '-o', dest, url], {stdio: 'inherit'});
  if (r.status !== 0) throw new Error(`download failed (${r.status}): ${url}`);
  const n = fs.statSync(dest).size;
  if (n < MIN_ZIP) throw new Error(`downloaded Chrome zip is only ${n} bytes: ${dest}`);
}

function usableZip(zip, buildId, folder) {
  const info = parseZip(zip);
  if (!info || info.buildId !== buildId || info.folder !== folder) return false;
  try { return fs.statSync(zip).size >= MIN_ZIP; } catch { return false; }
}

async function reextract(exe) {
  const platform = currentPlatform();
  const folder = FOLDER[platform];
  const root = path.join(cacheDir(), 'chrome');
  const fromExe = exe && installDirFromExe(exe);
  const split = fromExe && path.basename(fromExe).match(/^(?:mac_arm|mac|linux_arm|linux|win32|win64)-(\d+\.\d+\.\d+\.\d+)$/);
  const buildId = split ? split[1] : chromeBuildId();
  const dest = destFor(platform, buildId, root);
  let zip = walkZips(cacheDir()).find(z => usableZip(z, buildId, folder));
  if (!zip) {
    zip = path.join(root, `${buildId}-chrome-${folder}.zip`);
    const url = `https://storage.googleapis.com/chrome-for-testing-public/${buildId}/${folder}/chrome-${folder}.zip`;
    console.error(`No usable Chrome zip in ${root}. Downloading ${url}`);
    download(url, zip);
  } else {
    console.error(`Re-extracting cached ${zip}`);
  }
  console.error(`unzip ${zip} -> ${dest}`);
  unzip(zip, dest);
}

async function launch(puppeteer) {
  const exe = puppeteer.executablePath();
  if (!exe || !fs.existsSync(exe)) throw new Error(`Chrome executable is missing (${exe || 'no path'})`);
  const browser = await puppeteer.launch({
    headless: 'new',
    args: ['--allow-file-access-from-files', '--font-render-hinting=none'],
  });
  await browser.close();
  return exe;
}

async function main() {
  const puppeteer = require(path.join(__dirname, '..', 'node_modules', 'puppeteer'));
  let exe = null;
  try { exe = puppeteer.executablePath(); } catch { /* resolved again after extract */ }
  const install = exe && installDirFromExe(exe);
  const size = install ? dirSize(install) : 0;
  try {
    const ok = await launch(puppeteer);
    console.log('chrome ok', ok);
    return;
  } catch (err) {
    console.error('Chrome failed to launch:');
    console.error(err && err.stack ? err.stack : err);
  }
  // A full Chrome tree is a few hundred MB. The Node 26 failure left 448 KB and then dlopen'd.
  // A large tree that still won't launch is a different problem; don't delete it.
  if (size >= 80 * 1024 * 1024) {
    console.error(`Chrome at ${install} is already ${Math.round(size / 1e6)} MB, so this is not a truncated extract. Fix the error above and re-run setup.sh.`);
    process.exit(1);
  }
  if (exe && fs.existsSync(exe) && !exe.startsWith(cacheDir())) {
    console.error(`Chrome executable is outside the Puppeteer cache (${exe}). Not replacing it.`);
    process.exit(1);
  }
  console.error(`Chrome install is ${size} bytes. Puppeteer's extractor can report success after writing only part of the browser. Extracting with system unzip.`);
  try {
    await reextract(exe);
    const ok = await launch(puppeteer);
    console.log('chrome ok', ok);
  } catch (err) {
    console.error('Chrome still does not launch after re-extract. setup.sh cannot continue.');
    console.error(err && err.stack ? err.stack : err);
    process.exit(1);
  }
}

module.exports = {parseZip, currentPlatform, FOLDER, installDirFromExe, destFor, usableZip};

if (require.main === module) {
  main().catch(err => {
    console.error(err && err.stack ? err.stack : err);
    process.exit(1);
  });
}
