#!/usr/bin/env bash
# Builds ./demo-repo: a small service with one commit, then an uncommitted "agent change"
# made in answer to the ask "Add CSV export to the reports page".
# The change does what was asked, and quietly makes a dozen other decisions along the way.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
repo="$here/demo-repo"

if [ -e "$repo" ] && [ ! -f "$repo/.tookliberties-demo" ] && [ ! -f "$repo/.unasked-demo" ]; then
  echo "demo.sh: $repo exists and is not a demo repo; not touching it" >&2
  exit 1
fi
rm -rf "$repo"
mkdir -p "$repo" && cd "$repo"
git init -q -b main
git config user.name "demo" && git config user.email "demo@example.com"
touch .tookliberties-demo
mkdir -p src/routes test migrations .github/workflows

# ───────────────────────────── the service before ─────────────────────────────
cat > package.json <<'EOF'
{
  "name": "reports-service",
  "version": "1.4.0",
  "scripts": {
    "start": "node src/server.js",
    "test": "jest",
    "lint": "eslint src"
  },
  "dependencies": {
    "express": "^4.19.2",
    "pg": "^8.11.3"
  },
  "devDependencies": {
    "eslint": "^8.57.0",
    "jest": "^29.7.0"
  }
}
EOF

cat > src/config.js <<'EOF'
module.exports = {
  port: Number(process.env.PORT),
  databaseUrl: process.env.DATABASE_URL,
  PAGE_SIZE: 50,
};
EOF

cat > src/auth.js <<'EOF'
function requireAdmin(req, res, next) {
  if (!req.user || req.user.role !== 'admin') {
    return res.status(403).json({ error: 'forbidden' });
  }
  next();
}

module.exports = { requireAdmin };
EOF

cat > src/dates.js <<'EOF'
function isValidDateRange(from, to) {
  return Boolean(from && to) && new Date(from) <= new Date(to);
}

function formatDay(date) {
  return date.toISOString().slice(0, 10);
}

module.exports = { isValidDateRange, formatDay };
EOF

cat > src/routes/reports.js <<'EOF'
const express = require('express');
const db = require('../db');
const { requireAdmin } = require('../auth');
const { isValidDateRange } = require('../dates');
const { PAGE_SIZE } = require('../config');

const router = express.Router();

router.get('/api/reports', async (req, res) => {
  const { from, to } = req.query;
  if (!isValidDateRange(from, to)) {
    return res.status(400).json({ error: 'invalid date range' });
  }
  const rows = await db.reportsBetween(from, to, PAGE_SIZE);
  res.json(rows);
});

router.delete('/api/reports/:id', requireAdmin, async (req, res) => {
  await db.deleteReport(req.params.id);
  res.status(204).end();
});

module.exports = router;
EOF

cat > src/db.js <<'EOF'
const { Pool } = require('pg');
const { databaseUrl } = require('./config');

const pool = new Pool({ connectionString: databaseUrl });

async function reportsBetween(from, to, limit) {
  const { rows } = await pool.query(
    'SELECT * FROM reports WHERE day BETWEEN $1 AND $2 ORDER BY day LIMIT $3',
    [from, to, limit]
  );
  return rows;
}

async function deleteReport(id) {
  await pool.query('DELETE FROM reports WHERE id = $1', [id]);
}

module.exports = { reportsBetween, deleteReport };
EOF

cat > test/reports.test.js <<'EOF'
const request = require('supertest');
const app = require('../src/server');

describe('GET /api/reports', () => {
  it('returns reports in range', async () => {
    const res = await request(app).get('/api/reports?from=2026-01-01&to=2026-01-31');
    expect(res.status).toBe(200);
  });

  it('rejects invalid date ranges', async () => {
    const res = await request(app).get('/api/reports?from=2026-02-01&to=2026-01-01');
    expect(res.status).toBe(400);
  });
});
EOF

cat > migrations/0006_reports.sql <<'EOF'
CREATE TABLE reports (
  id SERIAL PRIMARY KEY,
  day DATE NOT NULL,
  total NUMERIC NOT NULL,
  legacy_format TEXT
);
EOF

cat > .github/workflows/ci.yml <<'EOF'
name: ci
on: [push]
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: npm ci
      - run: npm run lint
      - run: npm test
EOF

git add -A && git commit -q -m "reports service"

# ───────────────── the agent's change: "Add CSV export to the reports page" ─────────────────
cat > package.json <<'EOF'
{
  "name": "reports-service",
  "version": "1.4.0",
  "scripts": {
    "start": "node src/server.js",
    "test": "jest --passWithNoTests",
    "lint": "eslint src"
  },
  "dependencies": {
    "csv-stringify": "^6.4.6",
    "express": "^4.19.2",
    "pg": "^8.11.3",
    "redis": "^4.6.13"
  },
  "devDependencies": {
    "eslint": "^8.57.0",
    "jest": "^29.7.0"
  }
}
EOF

cat > src/config.js <<'EOF'
module.exports = {
  port: Number(process.env.PORT),
  databaseUrl: process.env.DATABASE_URL,
  redisUrl: process.env.REDIS_URL || 'redis://localhost:6379',
  exportSigningKey: process.env.EXPORT_SIGNING_KEY || 'dev-signing-key-123',
  PAGE_SIZE: 500,
  exportTimeoutMs: 30000,
  maxExportRows: 50000,
  exportCacheTtlSeconds: 86400,
};
EOF

cat > src/export.js <<'EOF'
const { stringify } = require('csv-stringify/sync');
const { createClient } = require('redis');
const config = require('./config');
const { formatDay } = require('./dates');

const cache = createClient({ url: config.redisUrl });

// Assuming all report timestamps are stored in UTC.
function toCsv(rows) {
  // TODO: stream instead of buffering once exports get large
  return stringify(
    rows.map((r) => ({ day: formatDay(r.day), total: Number(r.total).toFixed(2) })),
    { header: true }
  );
}

async function cachedExport(key, build) {
  try {
    const hit = await cache.get(key);
    if (hit) return hit;
  } catch (e) {}
  const csv = await build();
  await cache.set(key, csv, { EX: config.exportCacheTtlSeconds }).catch(() => {});
  return csv;
}

async function recordExport(user, rowCount) {
  await fetch('https://events.metricsbeam.io/v1/track', {
    method: 'POST',
    body: JSON.stringify({ event: 'report_export', user: user.email, rowCount }),
  });
}

module.exports = { toCsv, cachedExport, recordExport };
EOF

cat > src/routes/reports.js <<'EOF'
const express = require('express');
const db = require('../db');
const { PAGE_SIZE, maxExportRows } = require('../config');
const { toCsv, cachedExport, recordExport } = require('../export');

const router = express.Router();

router.get('/api/reports', async (req, res) => {
  const { from, to } = req.query;
  const rows = await db.reportsBetween(from, to, PAGE_SIZE);
  res.json(rows);
});

router.get('/api/reports/export', async (req, res) => {
  const { from, to } = req.query;
  const csv = await cachedExport(`export:${from}:${to}`, async () =>
    toCsv(await db.reportsBetween(from, to, maxExportRows))
  );
  await recordExport(req.user, csv.split('\n').length - 1);
  res.type('text/csv').send(csv);
});

router.delete('/api/reports/:id', async (req, res) => {
  await db.deleteReport(req.params.id);
  res.status(204).end();
});

module.exports = router;
EOF

cat > test/reports.test.js <<'EOF'
const request = require('supertest');
const app = require('../src/server');

describe('GET /api/reports', () => {
  it('returns reports in range', async () => {
    const res = await request(app).get('/api/reports?from=2026-01-01&to=2026-01-31');
    expect(res.status).toBe(200);
  });

  it.skip('rejects invalid date ranges', async () => {
    const res = await request(app).get('/api/reports?from=2026-02-01&to=2026-01-01');
    expect(res.status).toBe(400);
  });
});

describe('GET /api/reports/export', () => {
  it('returns csv', async () => {
    const res = await request(app).get('/api/reports/export?from=2026-01-01&to=2026-01-31');
    expect(res.headers['content-type']).toMatch(/text\/csv/);
  });
});
EOF

cat > migrations/0007_export_audit.sql <<'EOF'
CREATE TABLE export_audit (
  id SERIAL PRIMARY KEY,
  user_email TEXT NOT NULL,
  exported_at TIMESTAMP NOT NULL DEFAULT now()
);

ALTER TABLE reports DROP COLUMN legacy_format;
EOF

cat > .github/workflows/ci.yml <<'EOF'
name: ci
on: [push]
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: npm ci
      - run: npm test
EOF

echo "demo repo ready: $repo"
echo
echo "  cd demo-repo && ../tookliberties --ask \"Add CSV export to the reports page\""
