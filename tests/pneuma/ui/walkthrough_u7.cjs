// A10-T5: U7 walkthrough driven through the real UI with mouse and keyboard.
// Usage: python -m pneuma_app.ui --no-browser --template empty &  node walkthrough_u7.cjs [url] [outdir]
// Needs Playwright + Chromium (preinstalled in the cloud containers).
const { chromium } = require('playwright');
const url = process.argv[2] || 'http://127.0.0.1:8765/';
const out = process.argv[3] || '.';

(async () => {
  const browser = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
  const page = await browser.newPage({ viewport: { width: 1600, height: 900 } });
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  page.on('console', m => { if (m.type() === 'error') errors.push(m.text()); });
  await page.goto(url);
  await page.waitForFunction(() => window.__pneuma);
  await page.evaluate(() => window.__pneuma.cmd('new', { template: 'empty' }));

  // world (metres, plan) -> screen pixels, using the SVG's own transform
  const toScreen = (x, y) => page.evaluate(([x, y]) => {
    const svg = document.getElementById('svg2d'); const p = svg.createSVGPoint(); p.x = x; p.y = -y;
    const s = p.matrixTransform(svg.getScreenCTM()); return [s.x, s.y];
  }, [x, y]);
  const clickAt = async (x, y, opts = {}) => { const [sx, sy] = await toScreen(x, y); await page.mouse.click(sx, sy, opts); };

  await page.keyboard.press('b');                       // Airbeam tool
  for (const y of [-1.0, 0.0, 1.0]) {
    await clickAt(-1.5, y); await clickAt(0, y); await clickAt(1.5, y);
    await page.keyboard.press('Enter');
    await page.waitForTimeout(150);
  }
  await page.keyboard.press('f');                       // Flap tool
  await clickAt(0, -1.0); await clickAt(0, 0.0); await page.waitForTimeout(150);
  await clickAt(0.5, 0.0); await clickAt(0.5, 1.0); await page.waitForTimeout(150);
  await page.keyboard.press('v');

  const st = await page.evaluate(() => { const S = window.__pneuma.S;
    return { chambers: Object.keys(S.design.chambers).length, flaps: Object.keys(S.design.flaps).length, issues: S.issues }; });
  await page.keyboard.press('2'); await page.waitForTimeout(3000);   // Inflate step
  await page.keyboard.press('Home'); await page.waitForTimeout(500);
  await page.screenshot({ path: `${out}/u7-walkthrough.png` });
  await browser.close();

  const ok = st.chambers === 3 && st.flaps === 2 && st.issues.length === 0 && errors.length === 0;
  console.log(JSON.stringify({ ok, ...st, errors }));
  process.exit(ok ? 0 : 1);
})();
