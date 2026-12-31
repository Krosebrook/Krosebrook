import React, { useEffect, useId, useMemo, useState } from 'react';

/**
 * AccessibleCombobox - WAI-ARIA 1.2 & WCAG 2.2 AA editable combobox
 * (Gist f891b2bbee3dd16da8118c9618a73de9).
 *
 * Screen-reader & keyboard safeguards:
 * - Implements role="combobox" on <input> with aria-expanded, aria-controls,
 *   aria-autocomplete="list", and aria-activedescendant tracking virtual focus.
 * - Full keyboard navigation: ArrowDown, ArrowUp, Home, End, Enter (IME-safe), Escape.
 * - Scrolls the active option into view and reconciles selection state on free-text edits.
 * - Polite live-region status announces filtered option count without stealing focus.
 * - >= 44px touch targets on both input and option rows.
 */
export function AccessibleCombobox({
  label,
  options = [],
  onSelect,
  placeholder = 'Type to filter...',
}) {
  const baseId = useId();
  const inputId = `${baseId}-input`;
  const listboxId = `${baseId}-listbox`;

  const [query, setQuery] = useState('');
  const [isOpen, setIsOpen] = useState(false);
  const [activeIndex, setActiveIndex] = useState(-1);
  const [selectedId, setSelectedId] = useState(null);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return options;
    return options.filter((opt) => opt.label.toLowerCase().includes(q));
  }, [options, query]);

  const activeOption =
    isOpen && activeIndex >= 0 && activeIndex < filtered.length ? filtered[activeIndex] : null;
  const activeOptionDomId = activeOption ? `${baseId}-opt-${activeOption.id}` : undefined;

  useEffect(() => {
    if (!isOpen || !activeOptionDomId || typeof document === 'undefined') return;
    const el = document.getElementById(activeOptionDomId);
    if (el && typeof el.scrollIntoView === 'function') {
      el.scrollIntoView({ block: 'nearest' });
    }
  }, [isOpen, activeOptionDomId]);

  function commitSelection(option) {
    setQuery(option.label);
    setSelectedId(option.id);
    setIsOpen(false);
    setActiveIndex(-1);
    if (onSelect) onSelect(option);
  }

  function handleKeyDown(event) {
    const composing = Boolean(event.nativeEvent?.isComposing || event.isComposing);
    if (event.key === 'ArrowDown') {
      event.preventDefault();
      if (!isOpen) {
        setIsOpen(true);
        setActiveIndex(filtered.length > 0 ? 0 : -1);
      } else if (filtered.length > 0) {
        setActiveIndex((prev) => (prev < 0 ? 0 : (prev + 1) % filtered.length));
      }
    } else if (event.key === 'ArrowUp') {
      event.preventDefault();
      if (!isOpen) {
        setIsOpen(true);
        setActiveIndex(filtered.length > 0 ? filtered.length - 1 : -1);
      } else if (filtered.length > 0) {
        setActiveIndex((prev) => (prev <= 0 ? filtered.length - 1 : prev - 1));
      }
    } else if (event.key === 'Home' && isOpen && filtered.length > 0) {
      event.preventDefault();
      setActiveIndex(0);
    } else if (event.key === 'End' && isOpen && filtered.length > 0) {
      event.preventDefault();
      setActiveIndex(filtered.length - 1);
    } else if (event.key === 'Enter' && !composing && activeOption) {
      event.preventDefault();
      commitSelection(activeOption);
    } else if (event.key === 'Escape' && isOpen) {
      event.preventDefault();
      setIsOpen(false);
      setActiveIndex(-1);
    }
  }

  const statusAnnouncement = isOpen
    ? filtered.length === 0
      ? 'No matching options'
      : `${filtered.length} ${filtered.length === 1 ? 'option' : 'options'} available`
    : '';

  return (
    <div style={{ position: 'relative', display: 'flex', flexDirection: 'column', gap: '6px' }}>
      <label htmlFor={inputId} style={{ fontSize: '0.9375rem', fontWeight: 600, color: '#0f172a' }}>
        {label}
      </label>

      <input
        id={inputId}
        type="text"
        role="combobox"
        aria-autocomplete="list"
        aria-expanded={isOpen}
        aria-controls={listboxId}
        aria-activedescendant={activeOptionDomId}
        value={query}
        placeholder={placeholder}
        onFocus={() => setIsOpen(true)}
        onClick={() => setIsOpen(true)}
        onBlur={() => {
          setIsOpen(false);
          setActiveIndex(-1);
        }}
        onChange={(e) => {
          const nextValue = e.target.value;
          setQuery(nextValue);
          setIsOpen(true);
          setActiveIndex(-1);
          if (selectedId !== null) {
            const currentSelected = options.find((opt) => opt.id === selectedId);
            if (!currentSelected || currentSelected.label !== nextValue) {
              setSelectedId(null);
            }
          }
        }}
        onKeyDown={handleKeyDown}
        style={{
          minHeight: '44px',
          padding: '10px 12px',
          fontSize: '1rem',
          border: '2px solid #475569',
          borderRadius: '6px',
          color: '#0f172a',
          backgroundColor: '#ffffff',
        }}
      />

      <div role="status" aria-live="polite" aria-atomic="true" style={srOnlyStyle}>
        {statusAnnouncement}
      </div>

      <ul
        id={listboxId}
        role="listbox"
        aria-label={label}
        hidden={!isOpen}
        style={{
          margin: '4px 0 0 0',
          padding: '4px',
          listStyle: 'none',
          border: '1px solid #94a3b8',
          borderRadius: '6px',
          backgroundColor: '#ffffff',
          maxHeight: '240px',
          overflowY: 'auto',
        }}
      >
        {filtered.length === 0 ? (
          <li role="presentation" style={{ padding: '10px 12px', color: '#475569' }}>
            No matching results
          </li>
        ) : (
          filtered.map((option, index) => {
            const isActive = index === activeIndex;
            const isSelected = option.id === selectedId;
            return (
              <li
                key={option.id}
                id={`${baseId}-opt-${option.id}`}
                role="option"
                aria-selected={isSelected}
                onMouseDown={(e) => {
                  e.preventDefault();
                  commitSelection(option);
                }}
                style={{
                  minHeight: '44px',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  padding: '8px 12px',
                  borderRadius: '4px',
                  cursor: 'pointer',
                  backgroundColor: isActive ? '#e0f2fe' : 'transparent',
                  color: '#0f172a',
                  fontWeight: isSelected ? 700 : 400,
                  outline: isActive ? '2px solid #026BD2' : 'none',
                }}
              >
                <span>{option.label}</span>
                {isSelected ? <span aria-hidden="true">&#10003;</span> : null}
              </li>
            );
          })
        )}
      </ul>
    </div>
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

export default AccessibleCombobox;
