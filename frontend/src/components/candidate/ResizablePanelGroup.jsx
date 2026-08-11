import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';

function clamp(value, min, max) {
  return Math.min(max, Math.max(min, value));
}

function storedWidths(storageKey, defaults) {
  if (!storageKey) return defaults;
  try {
    const parsed = JSON.parse(localStorage.getItem(storageKey) || 'null');
    if (!Array.isArray(parsed) || parsed.length !== defaults.length) return defaults;
    return parsed.map((value, index) => Number.isFinite(value) ? value : defaults[index]);
  } catch {
    return defaults;
  }
}

export function ResizablePanelGroup({ panels, storageKey, className = '', children }) {
  const containerRef = useRef(null);
  const dragCleanupRef = useRef(null);
  const defaults = useMemo(() => panels.map((panel) => panel.default), [panels]);
  const [widths, setWidths] = useState(() => storedWidths(storageKey, defaults));
  const childArray = React.Children.toArray(children);

  useEffect(() => {
    setWidths((current) => current.length === panels.length ? current : defaults);
  }, [defaults, panels.length]);

  useEffect(() => {
    if (storageKey) localStorage.setItem(storageKey, JSON.stringify(widths));
  }, [storageKey, widths]);

  const reset = useCallback(() => setWidths(defaults), [defaults]);

  useEffect(() => () => {
    dragCleanupRef.current?.();
    dragCleanupRef.current = null;
  }, []);

  const resizePair = useCallback((dividerIndex, delta) => {
    setWidths((current) => {
      const next = [...current];
      const leftPanel = panels[dividerIndex];
      const rightPanel = panels[dividerIndex + 1];
      const leftMax = leftPanel.max ?? Number.POSITIVE_INFINITY;
      const rightMax = rightPanel.max ?? Number.POSITIVE_INFINITY;
      if (leftPanel.fluid && !rightPanel.fluid) {
        next[dividerIndex + 1] = clamp(next[dividerIndex + 1] - delta, rightPanel.min, rightMax);
        return next;
      }
      if (!leftPanel.fluid && rightPanel.fluid) {
        next[dividerIndex] = clamp(next[dividerIndex] + delta, leftPanel.min, leftMax);
        return next;
      }
      const nextLeft = clamp(next[dividerIndex] + delta, leftPanel.min, leftMax);
      const consumed = nextLeft - next[dividerIndex];
      const nextRight = clamp(next[dividerIndex + 1] - consumed, rightPanel.min, rightMax);
      const rightConsumed = next[dividerIndex + 1] - nextRight;
      next[dividerIndex] += rightConsumed;
      next[dividerIndex + 1] = nextRight;
      return next;
    });
  }, [panels]);

  const startDrag = useCallback((event, dividerIndex) => {
    event.preventDefault();
    dragCleanupRef.current?.();
    const pointerId = event.pointerId;
    let lastX = event.clientX;
    const target = event.currentTarget;
    target.setPointerCapture?.(pointerId);
    document.body.classList.add('is-resizing-panels');

    const onMove = (moveEvent) => {
      resizePair(dividerIndex, moveEvent.clientX - lastX);
      lastX = moveEvent.clientX;
    };
    const cleanup = () => {
      target.releasePointerCapture?.(pointerId);
      document.body.classList.remove('is-resizing-panels');
      window.removeEventListener('pointermove', onMove);
      window.removeEventListener('pointerup', cleanup);
      window.removeEventListener('pointercancel', cleanup);
      window.removeEventListener('blur', cleanup);
      dragCleanupRef.current = null;
    };
    dragCleanupRef.current = cleanup;
    window.addEventListener('pointermove', onMove);
    window.addEventListener('pointerup', cleanup, { once: true });
    window.addEventListener('pointercancel', cleanup, { once: true });
    window.addEventListener('blur', cleanup, { once: true });
  }, [resizePair]);

  const gridTemplateColumns = widths
    .map((width, index) => panels[index].fluid ? `minmax(${panels[index].min}px, 1fr)` : `minmax(${panels[index].min}px, ${width}px)`)
    .join(' var(--resize-divider-size) ');

  return (
    <div
      ref={containerRef}
      className={`resizable-panel-group ${className}`}
      style={{ gridTemplateColumns }}
    >
      {childArray.map((child, index) => (
        <React.Fragment key={`panel-${index}`}>
          <div className="resizable-panel min-w-0 overflow-hidden">{child}</div>
          {index < childArray.length - 1 && (
            <button
              type="button"
              className="resizable-divider"
              aria-label="Resize section"
              onPointerDown={(event) => startDrag(event, index)}
              onDoubleClick={reset}
              onKeyDown={(event) => {
                if (event.key === 'ArrowLeft') {
                  event.preventDefault();
                  resizePair(index, -24);
                }
                if (event.key === 'ArrowRight') {
                  event.preventDefault();
                  resizePair(index, 24);
                }
                if (event.key === 'Home') {
                  event.preventDefault();
                  reset();
                }
              }}
            />
          )}
        </React.Fragment>
      ))}
    </div>
  );
}
