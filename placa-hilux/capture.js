// Uso: MODEL=hilux|amarok node capture.js <carpeta_frames> [fps] [t1,t2,... para stills]
const { chromium } = require('playwright');
const path = require('path'); const fs = require('fs');
(async () => {
  const out = process.argv[2] || 'frames'; const fps = +(process.argv[3] || 30);
  const stills = process.argv[4] ? process.argv[4].split(',').map(Number) : null;
  fs.mkdirSync(out, { recursive: true });
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1080, height: 1920 }, deviceScaleFactor: 1 });
  await page.goto('file://' + path.resolve(__dirname, 'placa.html') + '?capture=1&m=' + (process.env.MODEL || 'hilux'));
  await page.evaluate(() => window.ready);
  const dur = await page.evaluate(() => window.DUR);
  const times = stills || [...Array(Math.round(dur * fps)).keys()].map(i => i / fps);
  for (let i = 0; i < times.length; i++) {
    await page.evaluate(t => window.render(t), times[i]);
    const name = stills ? `still_${times[i].toFixed(2)}.png` : String(i).padStart(4, '0') + '.png';
    await page.screenshot({ path: path.join(out, name) });
  }
  await browser.close();
})();
