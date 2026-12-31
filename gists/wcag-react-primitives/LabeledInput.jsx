import React, { useId } from 'react';

/**
 * LabeledInput - WCAG 2.2 AA form field primitive (Gist 258b94c144024361edc319af297376e0).
 *
 * Screen-reader & touch safeguards:
 * - Programmatically associates <label htmlFor>, caller aria-describedby, hint text,
 *   and validation error via useId().
 * - Sets aria-invalid={Boolean(error)} and announces validation failures via role="alert".
 * - Enforces >= 44px minimum control height (WCAG 2.5.8 Target Size).
 */
export function LabeledInput({
  label,
  hint,
  error,
  required = false,
  id: externalId,
  type = 'text',
  ...inputProps
}) {
  const generatedId = useId();
  const inputId = externalId || generatedId;
  const hintId = `${inputId}-hint`;
  const errorId = `${inputId}-error`;

  const { style: callerStyle, 'aria-describedby': callerDescribedBy, ...restInputProps } = inputProps;
  const describedBy = [callerDescribedBy, hint ? hintId : null, error ? errorId : null]
    .filter(Boolean)
    .join(' ') || undefined;

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
      <label
        htmlFor={inputId}
        style={{
          fontSize: '0.9375rem',
          fontWeight: 600,
          color: '#0f172a',
        }}
      >
        {label}
        {required ? (
          <span aria-hidden="true" style={{ color: '#b91c1c', marginLeft: '4px' }}>
            *
          </span>
        ) : null}
      </label>

      {hint ? (
        <p
          id={hintId}
          style={{
            margin: 0,
            fontSize: '0.8125rem',
            color: '#475569',
          }}
        >
          {hint}
        </p>
      ) : null}

      <input
        {...restInputProps}
        id={inputId}
        type={type}
        required={required}
        aria-required={required || undefined}
        aria-invalid={error ? 'true' : undefined}
        aria-describedby={describedBy}
        style={{
          padding: '10px 12px',
          fontSize: '1rem',
          lineHeight: 1.4,
          color: '#0f172a',
          backgroundColor: '#ffffff',
          border: `2px solid ${error ? '#b91c1c' : '#64748b'}`,
          borderRadius: '6px',
          ...callerStyle,
          minHeight: '44px',
        }}
      />

      {error ? (
        <p
          id={errorId}
          role="alert"
          style={{
            margin: 0,
            fontSize: '0.8125rem',
            fontWeight: 600,
            color: '#991b1b',
          }}
        >
          {error}
        </p>
      ) : null}
    </div>
  );
}

export default LabeledInput;
