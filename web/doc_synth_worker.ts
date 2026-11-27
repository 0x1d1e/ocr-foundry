import { AddressInfo } from 'node:net';
import path from 'node:path';
import { createDocSynthApp } from './src/pipeline/docSynthApp';
import { WEB_ROOT_DIR } from './src/pipeline/webRoot';

function parseCliArgs(argv: string[]): { port: number; workspace: string } {
  let port = 0;
  let workspace = '';
  for (let i = 0; i < argv.length; i++) {
    const tok = argv[i];
    if (tok === '--port' && i + 1 < argv.length) {
      const parsed = Number(argv[++i]);
      if (Number.isFinite(parsed) && parsed >= 0) {
        port = Math.trunc(parsed);
      }
    } else if (tok.startsWith('--port=')) {
      const parsed = Number(tok.slice('--port='.length));
      if (Number.isFinite(parsed) && parsed >= 0) {
        port = Math.trunc(parsed);
      }
    } else if (tok === '--workspace' && i + 1 < argv.length) {
      workspace = argv[++i];
    } else if (tok.startsWith('--workspace=')) {
      workspace = tok.slice('--workspace='.length);
    }
  }
  return { port, workspace };
}

async function main() {
  const { port, workspace } = parseCliArgs(process.argv.slice(2));
  const sampleOutDir = workspace
    ? path.resolve(workspace, 'doc_synth')
    : path.resolve(WEB_ROOT_DIR, 'sample_output');

  const { app, closeBrowser } = createDocSynthApp(sampleOutDir);

  const server = app.listen(port, '127.0.0.1', () => {
    const addr = server.address() as AddressInfo | null;
    const boundPort = addr?.port ?? port;
    process.stdout.write(JSON.stringify({ ready: true, url: `http://127.0.0.1:${boundPort}` }) + '\n');
  });

  let shuttingDown = false;
  const shutdown = async () => {
    if (shuttingDown) return;
    shuttingDown = true;
    await closeBrowser();
    await new Promise<void>((resolve) => {
      server.close(() => resolve());
      setTimeout(resolve, 1500);
    });
    process.exit(0);
  };

  process.on('SIGINT', () => {
    void shutdown();
  });
  process.on('SIGTERM', () => {
    void shutdown();
  });

  // Exit cleanly when parent Python process closes stdin
  process.stdin.resume();
  process.stdin.on('end', () => {
    void shutdown();
  });
  process.stdin.on('close', () => {
    void shutdown();
  });
}

main().catch((err) => {
  console.error('doc_synth_worker failed to start:', err);
  process.exit(1);
});
