#!/usr/bin/env node
// Zero-dependency WCAG 2.2 AA static contract verifier for the 4 React primitives
// tracked in gists/wcag-react-primitives/.
//
// Usage:
//   node verify_primitives.mjs --self-test

import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));

const CONTRACTS = [
  {
    file: 'LiveStatCard.jsx',
    gistId: '5d2c0ceb9aa8f1df149217e14030414c',
    mustInclude: ['useId', 'aria-labelledby', 'aria-live', 'aria-atomic="true"', 'role="status"'],
    mustNotInclude: ['<div onClick', 'aria-live="assertive"'],
  },
  {
    file: 'LabeledInput.jsx',
    gistId: '258b94c144024361edc319af297376e0',
    mustInclude: ['useId', 'htmlFor={inputId}', 'aria-invalid', 'aria-describedby', 'role="alert"', "minHeight: '44px'"],
    mustNotInclude: ['<div onClick', 'outline: "none"', "outline: 'none'"],
  },
  {
    file: 'AccessibleCombobox.jsx',
    gistId: 'f891b2bbee3dd16da8118c9618a73de9',
    mustInclude: [
      'role="combobox"',
      'aria-expanded={isOpen}',
      'aria-controls={listboxId}',
      'aria-activedescendant={activeOptionDomId}',
      'role="listbox"',
      'role="option"',
      'aria-selected={isSelected}',
      'ArrowDown',
      'ArrowUp',
      'Escape',
      "minHeight: '44px'",
    ],
    mustNotInclude: ['<div onClick'],
  },
  {
    file: 'AccessibleToggle.jsx',
    gistId: '2b90f93b8b0b7b5ef386df3dff7249b1',
    mustInclude: [
      'type="button"',
      'role="switch"',
      'aria-checked={Boolean(checked)}',
      'aria-labelledby={labelId}',
      'aria-describedby',
      "minHeight: '44px'",
    ],
    mustNotInclude: ['<div onClick', '<span onClick'],
  },
];

export function stripJsComments(source) {
  let out = '';
  let i = 0;
  const n = source.length;
  let quote = null;
  while (i < n) {
    const ch = source[i];
    const nxt = source[i + 1];
    if (quote) {
      out += ch;
      if (ch === '\\' && i + 1 < n) {
        out += source[i + 1];
        i += 2;
        continue;
      }
      if (ch === quote) {
        quote = null;
      }
      i += 1;
      continue;
    }
    if (ch === "'" || ch === '"' || ch === '`') {
      quote = ch;
      out += ch;
      i += 1;
      continue;
    }
    if (ch === '/' && nxt === '/') {
      const nl = source.indexOf('\n', i + 2);
      if (nl === -1) break;
      out += '\n';
      i = nl + 1;
      continue;
    }
    if (ch === '/' && nxt === '*') {
      const end = source.indexOf('*/', i + 2);
      if (end === -1) break;
      i = end + 2;
      continue;
    }
    out += ch;
    i += 1;
  }
  return out;
}

export function verifyPrimitives(baseDir = __dirname) {
  const checked = [];
  for (const spec of CONTRACTS) {
    const fullPath = path.join(baseDir, spec.file);
    assert.equal(fs.existsSync(fullPath), true, `Missing primitive file: ${fullPath}`);
    const rawSource = fs.readFileSync(fullPath, 'utf8');
    assert.ok(rawSource.length > 400, `${spec.file} appears truncated`);
    const codeOnly = stripJsComments(rawSource);

    for (const token of spec.mustInclude) {
      assert.ok(
        codeOnly.includes(token),
        `${spec.file} (${spec.gistId}) missing required WCAG/ARIA contract token: ${token}`
      );
    }
    for (const forbidden of spec.mustNotInclude) {
      assert.equal(
        codeOnly.includes(forbidden),
        false,
        `${spec.file} (${spec.gistId}) contains forbidden accessibility anti-pattern: ${forbidden}`
      );
    }
    checked.push(spec.file);
  }
  return checked;
}

function runSelfTest() {
  assert.equal(stripJsComments('/* avoid <div onClick> */\n<button type="button" />').includes('<div onClick'), false);
  assert.equal(stripJsComments('// <div onClick>\n<div onClick={fn} />').includes('<div onClick'), true);

  const verified = verifyPrimitives();
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'wcag-verify-'));
  try {
    for (const spec of CONTRACTS) {
      fs.copyFileSync(path.join(__dirname, spec.file), path.join(tmpDir, spec.file));
    }
    const togglePath = path.join(tmpDir, 'AccessibleToggle.jsx');
    fs.appendFileSync(togglePath, '\nexport const Bad = () => <div onClick={() => {}} />;\n', 'utf8');
    assert.throws(() => verifyPrimitives(tmpDir), /forbidden accessibility anti-pattern/);
  } finally {
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }
  console.log(`wcag-react-primitives self-test passed (${verified.length} components verified: ${verified.join(', ')})`);
}

const isDirectRun =
  Boolean(process.argv[1]) && import.meta.url === pathToFileURL(path.resolve(process.argv[1])).href;

if (isDirectRun) {
  runSelfTest();
}
