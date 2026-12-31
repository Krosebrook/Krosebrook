import React, { useId } from 'react';

/**
 * LiveStatCard - WCAG 2.2 AA accessible metric card (Gist 5d2c0ceb9aa8f1df149217e14030414c).
 *
 * Screen-reader safeguards:
 * - Binds <section> to its visible heading via useId() + aria-labelledby.
 * - Isolates dynamic metric announcements inside a dedicated polite live region
 *   with aria-atomic="true" so assistive tech reads the complete label + value + delta
 *   unit instead of bare numbers.
 * - Pairs directional trend symbols with non-color text labels (WCAG 1.4.1 Use of Color).
 */
export function LiveStatCard({
  label,
  value,
  unit = '',
  deltaText = '',
  trend = 'neutral', // 'up' | 'down' | 'neutral'
  announceChanges = true,
}) {
  const headingId = useId();

  const trendMeta = {
    up: { symbol: '\u25B2', srPrefix: 'Increased by', border: '#15803d', fg: '#14532d', bg: '#dcfce7' },
    down: { symbol: '\u25BC', srPrefix: 'Decreased by', border: '#b91c1c', fg: '#7f1d1d', bg: '#fee2e2' },
    neutral: { symbol: '\u2022', srPrefix: 'Unchanged:', border: '#475569', fg: '#1e293b', bg: '#f1f5f9' },
  }[trend] || { symbol: '\u2022', srPrefix: 'Change:', border: '#475569', fg: '#1e293b', bg: '#f1f5f9' };

  const formattedValue = unit ? `${value} ${unit}` : String(value);

  return (
    <section
      aria-labelledby={headingId}
      style={{
        border: '1px solid #cbd5e1',
        borderRadius: '8px',
        padding: '16px',
        backgroundColor: '#ffffff',
        color: '#0f172a',
      }}
    >
      <h3
        id={headingId}
        style={{
          margin: '0 0 8px 0',
          fontSize: '0.875rem',
          fontWeight: 600,
          color: '#334155',
        }}
      >
        {label}
      </h3>

      <div
        aria-live={announceChanges ? 'polite' : 'off'}
        aria-atomic="true"
        role="status"
      >
        <p
          style={{
            margin: 0,
            fontSize: '1.75rem',
            fontWeight: 700,
            lineHeight: 1.2,
            fontVariantNumeric: 'tabular-nums',
          }}
        >
          <span style={srOnlyStyle}>{`${label}: `}</span>
          {formattedValue}
        </p>

        {deltaText ? (
          <p
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: '6px',
              marginTop: '10px',
              marginBottom: 0,
              padding: '2px 8px',
              borderRadius: '4px',
              border: `1px solid ${trendMeta.border}`,
              backgroundColor: trendMeta.bg,
              color: trendMeta.fg,
              fontSize: '0.8125rem',
              fontWeight: 600,
            }}
          >
            <span aria-hidden="true">{trendMeta.symbol}</span>
            <span style={srOnlyStyle}>{`${trendMeta.srPrefix} `}</span>
            <span>{deltaText}</span>
          </p>
        ) : null}
      </div>
    </section>
  );
}

const srOnlyStyle = {
  position: 'absolute',
  width: '1px',
  height: '1px',
  padding: 0,
  margin: '-1px',
  overflow: 'hidden',
  clip: 'rect(0, 0, 0, 0)',
  whiteSpace: 'nowrap',
  border: 0,
};

export default LiveStatCard;
