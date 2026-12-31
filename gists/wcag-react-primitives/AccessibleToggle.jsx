import React, { useId } from 'react';

/**
 * AccessibleToggle - WCAG 2.2 AA switch control (Gist 2b90f93b8b0b7b5ef386df3dff7249b1).
 *
 * Screen-reader, keyboard, & motor safeguards:
 * - Uses a native <button type="button" role="switch" aria-checked={checked}> so Space and
 *   Enter work natively without synthetic key handlers or non-semantic clickable div wrappers.
 * - Includes explicit On/Off visual glyph markers so state never relies on color alone (WCAG 1.4.1).
 * - Guarantees >= 44px touch target height (WCAG 2.5.8).
 */
export function AccessibleToggle({
  label,
  description,
  checked,
  onChange,
  disabled = false,
}) {
  const labelId = useId();
  const descId = useId();

  return (
    <div
      style={{
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'space-between',
        gap: '16px',
      }}
    >
      <div>
        <span
          id={labelId}
          style={{
            display: 'block',
            fontSize: '0.9375rem',
            fontWeight: 600,
            color: '#0f172a',
          }}
        >
          {label}
        </span>
        {description ? (
          <p
            id={descId}
            style={{
              margin: '4px 0 0 0',
              fontSize: '0.8125rem',
              color: '#475569',
            }}
          >
            {description}
          </p>
        ) : null}
      </div>

      <button
        type="button"
        role="switch"
        aria-checked={Boolean(checked)}
        aria-labelledby={labelId}
        aria-describedby={description ? descId : undefined}
        disabled={disabled}
        onClick={() => {
          if (!disabled && onChange) {
            onChange(!checked);
          }
        }}
        style={{
          minWidth: '64px',
          minHeight: '44px',
          padding: '6px 10px',
          display: 'inline-flex',
          alignItems: 'center',
          justifyContent: checked ? 'flex-end' : 'flex-start',
          gap: '6px',
          borderRadius: '9999px',
          border: `2px solid ${checked ? '#026BD2' : '#475569'}`,
          backgroundColor: checked ? '#026BD2' : '#e2e8f0',
          color: checked ? '#ffffff' : '#0f172a',
          cursor: disabled ? 'not-allowed' : 'pointer',
          opacity: disabled ? 0.6 : 1,
          fontWeight: 700,
          fontSize: '0.75rem',
        }}
      >
        <span aria-hidden="true">{checked ? 'ON' : 'OFF'}</span>
        <span
          aria-hidden="true"
          style={{
            width: '20px',
            height: '20px',
            borderRadius: '50%',
            backgroundColor: checked ? '#ffffff' : '#334155',
          }}
        />
      </button>
    </div>
  );
}

export default AccessibleToggle;
