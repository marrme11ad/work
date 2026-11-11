// App-wide state: the signed-in user, site settings and navigation.
import { createContext, useContext } from 'react'
import type { Site, User } from '../api/types'

export type Go = (route: string) => void

export interface AppState {
  user: User | null
  site: Site
  go: Go
  refreshUser: () => Promise<void>
}

export const AppContext = createContext<AppState | null>(null)

export function useApp(): AppState {
  const ctx = useContext(AppContext)
  if (!ctx) throw new Error('useApp outside provider')
  return ctx
}
