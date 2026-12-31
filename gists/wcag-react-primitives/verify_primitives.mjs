#!/usr/bin/env node
// Zero-dependency WCAG 2.2 AA static contract verifier for the 4 React primitives
// tracked in gists/wcag-react-primitives/.
//
// Usage:
//   node verify_primitives.mjs --self-test

import assert from 'node:assert/strict';
import fs from 'node:fs';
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

function stripComments(source) {
  return source
    .replace(/\/\*[\s\S]*?\*\//g, '')
    .replace(/(^|[^:])\/\/.*$/gm, '$1');
}

export function verifyPrimitives(baseDir = __dirname) {
  const checked = [];
  for (const spec of CONTRACTS) {
    const fullPath = path.join(baseDir, spec.file);
    assert.equal(fs.existsSync(fullPath), true, `Missing primitive file: ${fullPath}`);
    const source = fs.readFileSync(fullPath, 'utf8');
    assert.ok(source.length > 400, `${spec.file} appears truncated`);
    const code = stripComments(source);

    for (const token of spec.mustInclude) {
      assert.ok(
        code.includes(token),
        `${spec.file} (${spec.gistId}) missing required WCAG/ARIA contract token: ${token}`
      );
    }
    for (const forbidden of spec.mustNotInclude) {
      assert.equal(
        code.includes(forbidden),
        false,
        `${spec.file} (${spec.gistId}) contains forbidden accessibility anti-pattern: ${forbidden}`
      );
    }
    checked.push(spec.file);
  }
  return checked;
}

const isDirectRun =
  Boolean(process.argv[1]) && import.meta.url === pathToFileURL(path.resolve(process.argv[1])).href;

if (isDirectRun) {
  const verified = verifyPrimitives();
  console.log(`wcag-react-primitives self-test passed (${verified.length} components verified: ${verified.join(', ')})`);
}
