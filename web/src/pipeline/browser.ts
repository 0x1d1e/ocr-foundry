import fs from 'node:fs';
import { Browser, chromium, Page } from 'playwright-core';

const CANDIDATE_CHROMIUM_PATHS = [
  process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH,
  '/ms-playwright/chrome-headless-shell-linux64/chrome-headless-shell',
  '/usr/bin/chromium',
  '/usr/bin/chromium-browser',
  '/usr/bin/google-chrome',
].filter((p): p is string => Boolean(p));

export function resolveChromiumExecutable(): string | undefined {
  for (const candidate of CANDIDATE_CHROMIUM_PATHS) {
    if (fs.existsSync(candidate)) return candidate;
  }
  return undefined;
}

export async function launchSynthesisBrowser(): Promise<Browser> {
  const executablePath = resolveChromiumExecutable();
  return chromium.launch({
    executablePath,
    headless: true,
    args: [
      '--no-sandbox',
      '--disable-setuid-sandbox',
      '--disable-dev-shm-usage',
      '--use-gl=angle',
      '--use-angle=swiftshader',
      '--enable-unsafe-swiftshader',
      '--disable-gpu-sandbox',
      '--font-render-hinting=none',
    ],
  });
}

export async function createSafePage(
  browser: Browser,
  viewport: { width: number; height: number },
  deviceScaleFactor = 1
): Promise<Page> {
  const page = await browser.newPage({ viewport, deviceScaleFactor });
  // Polyfill esbuild/tsx keepNames helper inside Chromium evaluate context
  await page.addInitScript('window.__name = function(fn) { return fn; };');
  return page;
}
