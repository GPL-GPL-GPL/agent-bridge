import type { ThreadMessage } from '@shared/types'
import styles from './ThreadViewer.module.css'

interface Props {
  messages: ThreadMessage[]
}

export default function ThreadViewer({ messages }: Props): JSX.Element {
  if (messages.length === 0) {
    return <div className={styles.empty}>No messages yet.</div>
  }

  return (
    <div className={styles.root}>
      <h2 className={styles.title}>Thread</h2>
      <div className={styles.messages}>
        {messages.map((msg) => (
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
        : 'var(--color-system)'

  const speakerLabel = msg.speaker.charAt(0).toUpperCase() + msg.speaker.slice(1)
  const isReview = msg.filename.includes('review')
  const isImplement = msg.filename.includes('implement')

  let badge = ''
  if (isReview) badge = 'REVIEW'
  else if (isImplement) badge = 'IMPLEMENT'

  const ts = msg.timestamp
    ? new Date(msg.timestamp).toLocaleString('en-US', {
        month: 'short',
        day: 'numeric',
        hour: '2-digit',
        minute: '2-digit'
      })
    : ''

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
