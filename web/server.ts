import express from 'express';
import path from 'node:path';
import { createServer as createViteServer } from 'vite';
import { createDocSynthApp } from './src/pipeline/docSynthApp';
import { WEB_ROOT_DIR } from './src/pipeline/webRoot';

const PORT = Number(process.env.PORT || 3000);
const SAMPLE_OUT_DIR = path.resolve(WEB_ROOT_DIR, 'sample_output');

async function startServer() {
  const { app, closeBrowser } = createDocSynthApp(SAMPLE_OUT_DIR, { standalone: true });

  const isProd = process.env.NODE_ENV === 'production';
  if (!isProd) {
    const vite = await createViteServer({
      server: { middlewareMode: true },
      appType: 'spa',
    });
    app.use(vite.middlewares);
  } else {
    const distDir = path.resolve(WEB_ROOT_DIR, '../src/ocr_foundry/web/static');
    app.use(express.static(distDir));
    app.get('*', (_req, res) => {
      res.sendFile(path.join(distDir, 'index.html'));
    });
  }

  const server = app.listen(PORT, '0.0.0.0', () => {
    console.log(`OCR Foundry Doc-Synth Studio server listening on http://localhost:${PORT}`);
  });

  const shutdownServer = async () => {
    await closeBrowser();
    await new Promise<void>((resolve) => {
      server.close(() => resolve());
      setTimeout(resolve, 1500);
    });
    process.exit(0);
  };

  process.on('SIGINT', () => {
    void shutdownServer();
  });
  process.on('SIGTERM', () => {
    void shutdownServer();
  });
}

startServer().catch((err) => {
  console.error('Failed to start server:', err);
  process.exit(1);
});
