import { contextBridge, ipcRenderer } from 'electron'
import type { Api } from '@shared/types'

const api: Api = {
  bridge: {
    listProjects: () => ipcRenderer.invoke('bridge:listProjects'),
    createProject: (name) => ipcRenderer.invoke('bridge:createProject', name),
    init: (projectPath, topic) => ipcRenderer.invoke('bridge:init', projectPath, topic),
    run: (projectPath) => ipcRenderer.invoke('bridge:run', projectPath),
    nudge: (projectPath) => ipcRenderer.invoke('bridge:nudge', projectPath),
    interject: (projectPath, message) => ipcRenderer.invoke('bridge:interject', projectPath, message),
    getSession: (projectPath) => ipcRenderer.invoke('bridge:getSession', projectPath),
    endSession: (projectPath) => ipcRenderer.invoke('bridge:endSession', projectPath),
    openFolder: (projectPath) => ipcRenderer.invoke('bridge:openFolder', projectPath),
    launchProject: (projectPath) => ipcRenderer.invoke('bridge:launchProject', projectPath)
  },
  log: {
    error: (msg, meta) => ipcRenderer.send('log:error', msg, meta),
    info: (msg, meta) => ipcRenderer.send('log:info', msg, meta)
  }
}

contextBridge.exposeInMainWorld('api', api)
