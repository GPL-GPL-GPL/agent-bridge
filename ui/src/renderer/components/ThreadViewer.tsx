import { useMemo } from 'react'
import type { ThreadMessage } from '@shared/types'
import styles from './ThreadViewer.module.css'

interface Props {
  messages: ThreadMessage[]
}

/**
 * Parse a timestamp string, treating timezone-naive strings as UTC.
 */
function parseTimestamp(raw: string): Date | null {
  if (!raw) return null
  // If the timestamp has no timezone indicator, assume UTC
  let normalized = raw.trim()
  if (!/[Zz]$/.test(normalized) && !/[+-]\d{2}:\d{2}$/.test(normalized)) {
    normalized += 'Z'
  }
  const d = new Date(normalized)
  return isNaN(d.getTime()) ? null : d
}

function formatTimestamp(raw: string): string {
  const d = parseTimestamp(raw)
  if (!d) return raw || ''
  return d.toLocaleString('en-US', {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hour12: true,
  })
}

function getBadge(filename: string): string {
  if (filename.includes('review')) return 'REVIEW'
  if (filename.includes('implement')) return 'IMPLEMENT'
  if (filename.includes('fix')) return 'FIX'
  if (filename.includes('validate')) return 'VALIDATE'
  if (filename.includes('nudge')) return 'NUDGE'
  if (filename.includes('architect')) return 'ARCHITECT'
  if (filename.includes('frontend')) return 'FRONTEND'
  if (filename.includes('backend')) return 'BACKEND'
  if (filename.includes('qa')) return 'QA'
  return ''
}

export default function ThreadViewer({ messages }: Props): JSX.Element {
  // Show newest messages first
  const reversed = useMemo(() => [...messages].reverse(), [messages])

  if (reversed.length === 0) {
    return <div className={styles.empty}>No messages yet.</div>
  }

  return (
    <div className={styles.root}>
      <h2 className={styles.title}>Thread ({messages.length} messages, newest first)</h2>
      <div className={styles.messages}>
        {reversed.map((msg) => (
          <MessageCard key={msg.filename} msg={msg} />
        ))}
      </div>
    </div>
  )
}

function MessageCard({ msg }: { msg: ThreadMessage }): JSX.Element {
  const speakerColor =
    msg.speaker === 'claude'
      ? 'var(--color-claude)'
      : msg.speaker === 'codex'
        ? 'var(--color-codex)'
        : msg.speaker === 'user'
          ? 'var(--color-success)'
          : 'var(--color-system)'

  const speakerLabel = msg.speaker.charAt(0).toUpperCase() + msg.speaker.slice(1)
  const badge = getBadge(msg.filename)
  const ts = formatTimestamp(msg.timestamp)

  return (
    <div className={styles.message}>
      <div className={styles.messageHeader}>
        <div
          className={styles.speakerDot}
          style={{ background: speakerColor }}
        />
        <span className={styles.speakerName} style={{ color: speakerColor }}>
          {speakerLabel}
        </span>
        {badge && <span className={styles.badge}>{badge}</span>}
        <span className={styles.messageTs}>{ts}</span>
        <span className={styles.messageFile}>{msg.filename}</span>
      </div>
      <div className={styles.messageBody}>
        {msg.body}
      </div>
    </div>
  )
}
