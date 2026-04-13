import { contextBridge, ipcRenderer } from 'electron'
import type { Api, CollaborationMode } from '@shared/types'

const api: Api = {
  bridge: {
    listProjects: () => ipcRenderer.invoke('bridge:listProjects'),
    createProject: (name) => ipcRenderer.invoke('bridge:createProject', name),
    init: (projectPath, topic, mode?: CollaborationMode, traits?: string[]) =>
      ipcRenderer.invoke('bridge:init', projectPath, topic, mode, traits),
    run: (projectPath) => ipcRenderer.invoke('bridge:run', projectPath),
    nudge: (projectPath) => ipcRenderer.invoke('bridge:nudge', projectPath),
    interject: (projectPath, message) => ipcRenderer.invoke('bridge:interject', projectPath, message),
    getSession: (projectPath) => ipcRenderer.invoke('bridge:getSession', projectPath),
    endSession: (projectPath) => ipcRenderer.invoke('bridge:endSession', projectPath),
    openFolder: (projectPath) => ipcRenderer.invoke('bridge:openFolder', projectPath),
    launchProject: (projectPath) => ipcRenderer.invoke('bridge:launchProject', projectPath),
    saveHistory: (projectPath) => ipcRenderer.invoke('bridge:saveHistory', projectPath),
    listHistory: () => ipcRenderer.invoke('bridge:listHistory'),
  },
  log: {
    error: (msg, meta) => ipcRenderer.send('log:error', msg, meta),
    info: (msg, meta) => ipcRenderer.send('log:info', msg, meta)
  },
  onLogLine: (callback) => {
    const handler = (_event: Electron.IpcRendererEvent, line: string): void => {
      callback(line)
    }
    ipcRenderer.on('bridge:logLine', handler)
    return () => ipcRenderer.removeListener('bridge:logLine', handler)
  }
}

contextBridge.exposeInMainWorld('api', api)
