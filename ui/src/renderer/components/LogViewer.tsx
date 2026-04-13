import { useEffect, useRef, useState, useCallback } from 'react'
import styles from './LogViewer.module.css'

interface LogLine {
  text: string
  source: 'bridge' | 'claude' | 'codex' | 'unknown'
}

function classifyLine(raw: string): LogLine {
  if (raw.includes('[claude/')) return { text: raw, source: 'claude' }
  if (raw.includes('[codex/')) return { text: raw, source: 'codex' }
  if (raw.includes('[INFO]') || raw.includes('[ERROR]') || raw.includes('[WARNING]'))
    return { text: raw, source: 'bridge' }
  return { text: raw, source: 'unknown' }
}

export default function LogViewer(): JSX.Element {
  const [lines, setLines] = useState<LogLine[]>([])
  const [filter, setFilter] = useState<'all' | 'claude' | 'codex' | 'bridge'>('all')
  const containerRef = useRef<HTMLPreElement>(null)
  const isNearBottomRef = useRef(true)

  // Track whether user is scrolled near the bottom
  const handleScroll = useCallback(() => {
    const el = containerRef.current
    if (!el) return
    const threshold = 80 // pixels from bottom
    isNearBottomRef.current = el.scrollHeight - el.scrollTop - el.clientHeight < threshold
  }, [])

  useEffect(() => {
    const unsub = window.api.onLogLine((raw) => {
      setLines((prev) => {
        const next = [...prev, classifyLine(raw)]
        // Cap at 2000 lines to prevent memory bloat
        if (next.length > 2000) return next.slice(-1500)
        return next
      })
    })
    return unsub
  }, [])

  // Auto-scroll only if user was already near the bottom
  useEffect(() => {
    if (isNearBottomRef.current && containerRef.current) {
      containerRef.current.scrollTop = containerRef.current.scrollHeight
    }
  }, [lines.length])

  const filtered = filter === 'all'
    ? lines
    : lines.filter((l) => l.source === filter)

  return (
    <div className={styles.root}>
      <div className={styles.toolbar}>
        <span className={styles.toolbarLabel}>Live Agent Output</span>
        <div className={styles.filters}>
          {(['all', 'claude', 'codex', 'bridge'] as const).map((f) => (
            <button
              key={f}
              className={`${styles.filterBtn} ${filter === f ? styles.filterBtnActive : ''}`}
              onClick={() => setFilter(f)}
            >
              {f === 'all' ? 'All' : f.charAt(0).toUpperCase() + f.slice(1)}
            </button>
          ))}
        </div>
        <button
          className={styles.clearBtn}
          onClick={() => setLines([])}
        >
          Clear
        </button>
      </div>
      <pre className={styles.output} ref={containerRef} onScroll={handleScroll}>
        {filtered.length === 0 && (
          <span className={styles.empty}>
            No output yet. Start or resume a bridge session to see live agent output.
          </span>
        )}
        {filtered.map((line, i) => (
          <div key={i} className={`${styles.line} ${styles[`line_${line.source}`] ?? ''}`}>
            {line.text}
          </div>
        ))}
      </pre>
    </div>
  )
}
