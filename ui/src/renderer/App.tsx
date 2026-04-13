import { useEffect } from 'react'
import { useAppStore } from './state/store'
import Shell from './components/Shell'

export default function App(): JSX.Element {
  const refreshProjects = useAppStore((s) => s.refreshProjects)

  useEffect(() => {
    refreshProjects()
  }, [refreshProjects])

  return <Shell />
}
