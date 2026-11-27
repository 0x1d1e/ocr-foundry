import { Browser } from 'playwright-core';
import { KHMER_SHAPING_TEST_CLUSTERS } from '../synth/khmer';
import { KhmerSelfTestReport, SelfTestClusterResult } from '../synth/types';
import { createSafePage } from './browser';
import { buildEmbeddedFontCss } from './fontCss';

/**
 * Startup Khmer text-shaping self-test.
 * Renders tricky Khmer coeng subscript & stacked-vowel clusters in Chromium using bundled OFL fonts
 * and verifies HarfBuzz shaping (ligature width compression vs decomposed glyphs, vertical ink height, non-empty ink).
 * Throws an error if Khmer shaping is broken.
 */
export async function runKhmerShapingSelfTest(
  browser: Browser,
  fontsToVerify: string[] = ['Noto Sans Khmer', 'Battambang', 'Moul']
): Promise<KhmerSelfTestReport> {
  const page = await createSafePage(browser, { width: 640, height: 320 });
  try {
    const fontCss = buildEmbeddedFontCss(fontsToVerify);
    await page.setContent(
      `<!doctype html><html><head><meta charset="UTF-8"/><style>${fontCss}</style><script>window.__name=function(f){return f;};</script></head><body><canvas id="c" width="520" height="160"></canvas></body></html>`,
      { waitUntil: 'load' }
    );
    await page.evaluate(async (fonts) => {
      await Promise.all(fonts.map((f) => document.fonts.load(`44px "${f}"`, 'ស្ដ្រីសង្គ្រាមក្ដីខ្ញុំប្រទេសអភិវឌ្ឍន៍')));
      await document.fonts.ready;
    }, fontsToVerify);

    const results: SelfTestClusterResult[] = await page.evaluate(
      ({ clusters, fonts }) => {
        const canvas = document.getElementById('c') as HTMLCanvasElement;
        const ctx = canvas.getContext('2d')!;
        const out: SelfTestClusterResult[] = [];

        function measureInk(text: string, fontFamily: string) {
          ctx.clearRect(0, 0, canvas.width, canvas.height);
          ctx.fillStyle = '#ffffff';
          ctx.fillRect(0, 0, canvas.width, canvas.height);
          ctx.fillStyle = '#000000';
          ctx.font = `44px "${fontFamily}"`;
          ctx.textBaseline = 'middle';
          ctx.fillText(text, 24, 80);

          const img = ctx.getImageData(0, 0, canvas.width, canvas.height).data;
          let minX = canvas.width;
          let maxX = 0;
          let minY = canvas.height;
          let maxY = 0;
          let inkPixels = 0;
          for (let y = 0; y < canvas.height; y++) {
            for (let x = 0; x < canvas.width; x++) {
              const idx = (y * canvas.width + x) * 4;
              if (img[idx] < 210) {
                inkPixels++;
                if (x < minX) minX = x;
                if (x > maxX) maxX = x;
                if (y < minY) minY = y;
                if (y > maxY) maxY = y;
              }
            }
          }
          const inkWidth = inkPixels > 0 ? maxX - minX + 1 : 0;
          const inkHeight = inkPixels > 0 ? maxY - minY + 1 : 0;
          const metricsWidth = ctx.measureText(text).width;
          return { inkPixels, inkWidth, inkHeight, metricsWidth };
        }

        for (const font of fonts) {
          for (const item of clusters) {
            const shaped = measureInk(item.cluster, font);
            const decomposed = measureInk(item.decomposed, font);
            const ratio = decomposed.metricsWidth > 0 ? shaped.metricsWidth / decomposed.metricsWidth : 1;

            let passed = true;
            let reason: string | undefined;
            if (shaped.inkPixels < 80) {
              passed = false;
              reason = `Insufficient ink pixels (${shaped.inkPixels}) — missing glyph or font failed to load`;
            } else if (ratio >= 0.88) {
              passed = false;
              reason = `Shaped width ratio ${ratio.toFixed(2)} too high — coeng subscripts may not be ligating`;
            } else if (item.expectVerticalStack && shaped.inkHeight < 34) {
              passed = false;
              reason = `Vertical ink span ${shaped.inkHeight}px too short for stacked coeng/vowel cluster`;
            }

            out.push({
              cluster: item.cluster,
              label: item.label,
              font,
              passed,
              inkPixels: shaped.inkPixels,
              shapedWidth: Number(shaped.metricsWidth.toFixed(1)),
              decomposedWidth: Number(decomposed.metricsWidth.toFixed(1)),
              widthRatio: Number(ratio.toFixed(3)),
              inkHeight: shaped.inkHeight,
              reason,
            });
          }
        }
        return out;
      },
      { clusters: [...KHMER_SHAPING_TEST_CLUSTERS], fonts: fontsToVerify }
    );

    const passed = results.every((r) => r.passed);
    const report: KhmerSelfTestReport = {
      passed,
      checkedAt: new Date().toISOString(),
      chromiumVersion: browser.version(),
      clusters: results,
    };

    if (!passed) {
      const failed = results.filter((r) => !r.passed);
      throw new Error(
        `Khmer shaping startup self-test FAILED (${failed.length}/${results.length} clusters): ` +
          failed.map((f) => `${f.font}/${f.cluster}: ${f.reason}`).join('; ')
      );
    }

    return report;
  } finally {
    await page.close();
  }
}
