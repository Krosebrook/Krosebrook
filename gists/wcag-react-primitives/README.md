# wcag-react-primitives

Static WCAG 2.2 AA and WAI-ARIA 1.2 contract-checked React 19 UI primitives corresponding to the four component gists indexed in [`gists/MANIFEST.json`](../MANIFEST.json).

## Components included

| File | Public Gist ID | WCAG 2.2 AA & WAI-ARIA 1.2 contract |
| :--- | :--- | :--- |
| [`LiveStatCard.jsx`](LiveStatCard.jsx) | `5d2c0ceb9aa8f1df149217e14030414c` | `<section aria-labelledby>`, atomic `aria-live="polite"` status region, non-color directional symbols + `sr-only` prefixes (WCAG 1.4.1, 4.1.3). |
| [`LabeledInput.jsx`](LabeledInput.jsx) | `258b94c144024361edc319af297376e0` | `useId()` `<label htmlFor>`, conditional `aria-describedby` merging caller + hint + error IDs, `aria-invalid`, `role="alert"`, `44px` minimum target height (WCAG 1.3.1, 2.5.8, 3.3.1). |
| [`AccessibleCombobox.jsx`](AccessibleCombobox.jsx) | `f891b2bbee3dd16da8118c9618a73de9` | WAI-ARIA 1.2 `role="combobox"` with `aria-expanded`, `aria-controls`, `aria-activedescendant`, IME-safe `Enter`, active-option scroll sync, and polite match-count announcement. |
| [`AccessibleToggle.jsx`](AccessibleToggle.jsx) | `2b90f93b8b0b7b5ef386df3dff7249b1` | Native `<button type="button" role="switch" aria-checked>`, explicit `ON`/`OFF` non-color labels, `44px` hit target (WCAG 1.4.1, 2.1.1, 2.5.8, 4.1.2). |

## Verification

```bash
node gists/wcag-react-primitives/verify_primitives.mjs --self-test
```
