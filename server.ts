import { execSync, spawn, type ChildProcess } from 'node:child_process';
import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import express, { type Request, type Response } from 'express';

const PORT = Number(process.env.PORT || 3000);
const FASTAPI_HOST = '127.0.0.1';
const FASTAPI_PORT = Number(process.env.FASTAPI_PORT || 8088);
const ROOT_DIR = process.cwd();
const FRONTEND_DIR = path.join(ROOT_DIR, 'frontend');
const ASSETS_DIR = path.join(ROOT_DIR, 'src', 'assets');

let pythonProc: ChildProcess | null = null;
let fastApiReady = false;
let bootstrapPromise: Promise<void> | null = null;

function getVenvPython(): string {
  return path.join(ROOT_DIR, '.venv', 'bin', 'python');
}

function hasBackendDependencies(pyBin: string): boolean {
  if (!fs.existsSync(pyBin)) return false;
  try {
    execSync(`"${pyBin}" -c "import fastapi, uvicorn, sqlalchemy, argon2, jwt"`, {
      cwd: ROOT_DIR,
      stdio: 'ignore',
    });
    return true;
  } catch {
    return false;
  }
}

function ensurePythonEnvironment(): string {
  const venvPython = getVenvPython();
  if (hasBackendDependencies(venvPython)) {
    return venvPython;
  }

  // Check if system python3 already has dependencies installed
  try {
    execSync('python3 -c "import fastapi, uvicorn, sqlalchemy, argon2, jwt"', {
      cwd: ROOT_DIR,
      stdio: 'ignore',
    });
    return 'python3';
  } catch {
    // Bootstrap isolated .venv via uv (handles fresh container boots automatically)
  }

  console.log('Bootstrapping Python virtual environment for FastAPI backend...');
  const homeBinUv = path.join(process.env.HOME || '/root', '.local', 'bin', 'uv');
  let uvCmd = fs.existsSync(homeBinUv) ? homeBinUv : 'uv';

  try {
    execSync(`"${uvCmd}" --version`, { stdio: 'ignore' });
  } catch {
    execSync('curl -LsSf https://astral.sh/uv/install.sh | sh', {
      cwd: ROOT_DIR,
      stdio: 'inherit',
      shell: '/bin/bash',
    });
    uvCmd = homeBinUv;
  }

  if (!fs.existsSync(venvPython)) {
    execSync(`"${uvCmd}" venv .venv --python python3`, { cwd: ROOT_DIR, stdio: 'inherit' });
  }
  execSync(
    `"${uvCmd}" pip install --python "${venvPython}" -r backend/requirements.txt`,
    { cwd: ROOT_DIR, stdio: 'inherit' }
  );
  return venvPython;
}

function startFastApiBackend(): void {
  const pyBin = ensurePythonEnvironment();
  pythonProc = spawn(
    pyBin,
    ['-m', 'uvicorn', 'backend.app.main:app', '--host', FASTAPI_HOST, '--port', String(FASTAPI_PORT)],
    {
      cwd: ROOT_DIR,
      stdio: 'inherit',
      env: { ...process.env },
    }
  );

  pythonProc.on('exit', (code, signal) => {
    fastApiReady = false;
    if (code !== 0 && signal !== 'SIGTERM' && signal !== 'SIGINT') {
      console.error(`FastAPI backend exited unexpectedly (code=${code}, signal=${signal})`);
    }
  });
}

async function ensureFastApiReady(timeoutMs = 30000): Promise<void> {
  if (fastApiReady) return;
  if (bootstrapPromise) {
    return bootstrapPromise;
  }

  bootstrapPromise = (async () => {
    if (!pythonProc) {
      startFastApiBackend();
    }
    const started = Date.now();
    while (Date.now() - started < timeoutMs) {
      const ok = await new Promise<boolean>((resolve) => {
        const req = http.get(
          { host: FASTAPI_HOST, port: FASTAPI_PORT, path: '/api/health', timeout: 800 },
          (res) => {
            res.resume();
            resolve(res.statusCode === 200);
          }
        );
        req.on('error', () => resolve(false));
        req.on('timeout', () => {
          req.destroy();
          resolve(false);
        });
      });
      if (ok) {
        fastApiReady = true;
        return;
      }
      await new Promise((r) => setTimeout(r, 200));
    }
    throw new Error(`FastAPI backend did not respond on ${FASTAPI_HOST}:${FASTAPI_PORT}`);
  })();

  try {
    await bootstrapPromise;
  } finally {
    bootstrapPromise = null;
  }
}

async function proxyToFastApi(req: Request, res: Response): Promise<void> {
  try {
    await ensureFastApiReady();
  } catch (err) {
    if (!res.headersSent) {
      res.status(503).json({
        detail: 'Backend API is starting up. Please retry in a moment.',
        error: err instanceof Error ? err.message : String(err),
      });
    }
    return;
  }

  const headers: http.OutgoingHttpHeaders = { ...req.headers };
  const forwardedProto = req.headers['x-forwarded-proto'] || req.protocol;
  const forwardedHost = req.headers['x-forwarded-host'] || req.headers.host;
  if (forwardedProto) headers['x-forwarded-proto'] = forwardedProto;
  if (forwardedHost) headers['x-forwarded-host'] = forwardedHost;

  const proxyReq = http.request(
    {
      host: FASTAPI_HOST,
      port: FASTAPI_PORT,
      path: req.originalUrl,
      method: req.method,
      headers,
    },
    (proxyRes) => {
      res.status(proxyRes.statusCode || 502);
      for (const [key, val] of Object.entries(proxyRes.headers)) {
        if (val !== undefined) {
          res.setHeader(key, val);
        }
      }
      proxyRes.pipe(res);
    }
  );

  proxyReq.on('error', (err) => {
    if (!res.headersSent) {
      res.status(502).json({ detail: 'Backend API unavailable', error: err.message });
    }
  });

  req.pipe(proxyReq);
}

function bootstrap(): void {
  const app = express();
  app.set('trust proxy', true);

  app.use(['/api', '/docs', '/redoc', '/openapi.json', '/uploads'], (req, res) => {
    void proxyToFastApi(req, res);
  });

  if (fs.existsSync(ASSETS_DIR)) {
    app.use('/src/assets', express.static(ASSETS_DIR));
  }

  app.use(express.static(FRONTEND_DIR, { extensions: ['html'] }));

  app.get('/', (_req, res) => {
    res.sendFile(path.join(FRONTEND_DIR, 'index.html'));
  });

  const server = app.listen(PORT, '0.0.0.0', () => {
    console.log(`CodeCraft Academy listening on http://localhost:${PORT} (FastAPI on :${FASTAPI_PORT})`);
    void ensureFastApiReady().catch((err) => {
      console.error('Failed to initialize FastAPI backend:', err);
    });
  });

  const shutdown = () => {
    server.close();
    if (pythonProc && !pythonProc.killed) {
      pythonProc.kill('SIGTERM');
    }
    process.exit(0);
  };
  process.on('SIGINT', shutdown);
  process.on('SIGTERM', shutdown);
}

bootstrap();
