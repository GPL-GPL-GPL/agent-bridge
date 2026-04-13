import { app } from 'electron'
import { existsSync, mkdirSync } from 'node:fs'
import { join } from 'node:path'
import pino from 'pino'

let loggerInstance: pino.Logger | null = null

export function getLogger(): pino.Logger {
  if (loggerInstance) return loggerInstance

  const logsDir = join(app.getPath('userData'), 'logs')
  if (!existsSync(logsDir)) {
    mkdirSync(logsDir, { recursive: true })
  }
  const logFile = join(logsDir, 'app.log')

  loggerInstance = pino(
    {
      level: process.env.LOG_LEVEL ?? 'info',
      timestamp: pino.stdTimeFunctions.isoTime,
      base: { pid: process.pid, app: 'agent-bridge-ui' }
    },
    pino.multistream([
      { stream: pino.destination({ dest: logFile, sync: false, mkdir: true }) },
      { stream: process.stdout }
    ])
  )

  return loggerInstance
}

export function logError(msg: string, err: unknown, meta: Record<string, unknown> = {}): void {
  const log = getLogger()
  const errorMeta =
    err instanceof Error
      ? { err: { message: err.message, stack: err.stack, name: err.name } }
      : { err }
  log.error({ ...meta, ...errorMeta }, msg)
}
