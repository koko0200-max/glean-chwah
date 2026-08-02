#!/usr/bin/env node
/**
 * Flint Bridge v2 — JSON stdin → compiled chart spec stdout.
 *
 * Improved over v1:
 *   - Tries multiple require() paths to locate flint-chart
 *   - Graceful error messages with actionable hints
 *   - Supports ECharts / Vega-Lite / Chart.js backends
 *
 * Usage:
 *   node flint_bridge.js < input.json
 *
 * Input (stdin): JSON { data, semantic_types, chart_spec, backend? }
 * Output (stdout): JSON string of the compiled chart specification.
 * Output (stderr on error): JSON { error, hint }
 */

'use strict';

const path = require('path');

// ── Locate flint-chart module ──────────────────────────────────────────────

function loadFlint() {
  // 1. Try NODE_PATH (set by the Python backend)
  if (process.env.NODE_PATH) {
    const p = path.join(process.env.NODE_PATH, 'flint-chart');
    try {
      return require(p);
    } catch (e) {
      // Continue to next candidate
    }
  }

  // 2. Try require('flint-chart') (global or local install)
  try {
    return require('flint-chart');
  } catch (e) {
    // Continue
  }

  // 3. Try relative to script location (project root node_modules)
  const scriptDir = __dirname;
  const candidates = [
    path.join(scriptDir, '..', '..', 'node_modules', 'flint-chart'),
    path.join(scriptDir, '..', 'node_modules', 'flint-chart'),
    path.join(scriptDir, 'node_modules', 'flint-chart'),
  ];
  for (const p of candidates) {
    try {
      return require(p);
    } catch (e) {
      // Continue
    }
  }

  return null;
}

// ── Main ───────────────────────────────────────────────────────────────────

let input = '';
process.stdin.setEncoding('utf8');
process.stdin.on('data', (chunk) => { input += chunk; });
process.stdin.on('end', () => {
  const flint = loadFlint();

  if (!flint) {
    const hint = 'flint-chart not found. Install with: npm install flint-chart';
    process.stderr.write(JSON.stringify({ error: hint }));
    process.exit(1);
  }

  let parsed;
  try {
    parsed = JSON.parse(input);
  } catch (e) {
    process.stderr.write(JSON.stringify({ error: 'Invalid JSON input: ' + e.message }));
    process.exit(1);
  }

  const { data, semantic_types, chart_spec, backend } = parsed;
  const assemblyInput = { data, semantic_types, chart_spec };

  try {
    let result;

    // Determine which assembler to use
    const backendName = (backend || 'echarts').toLowerCase();
    let assembler;

    if (backendName === 'echarts' && typeof flint.assembleECharts === 'function') {
      assembler = flint.assembleECharts;
    } else if (backendName === 'chartjs' && typeof flint.assembleChartjs === 'function') {
      assembler = flint.assembleChartjs;
    } else if (backendName === 'vegalite' && typeof flint.assembleVegaLite === 'function') {
      assembler = flint.assembleVegaLite;
    } else {
      // Fallback: try any assembler that exists
      assembler = flint.assembleECharts || flint.assembleVegaLite || flint.assembleChartjs;
    }

    if (!assembler) {
      process.stderr.write(JSON.stringify({
        error: 'No valid assembler found in flint-chart module',
        available: Object.keys(flint),
      }));
      process.exit(1);
    }

    result = assembler(assemblyInput);
    process.stdout.write(JSON.stringify(result));

  } catch (err) {
    process.stderr.write(JSON.stringify({ error: err.message }));
    process.exit(1);
  }
});
