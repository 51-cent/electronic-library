import { useQueryClient } from '@tanstack/react-query'
import { createContext, useContext, useEffect, useState, useSyncExternalStore } from 'react'
import type { ReactNode } from 'react'
import { AuthSession, privateQueryKey } from './session'

const AuthContext = createContext<AuthSession | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
    const [session] = useState(() => new AuthSession())
    const queryClient = useQueryClient()

    useEffect(() => {
        const currentUserId = () => {
            const state = session.getSnapshot()
            return state.status === 'authenticated' ? state.user.id : undefined
        }
        let previousUserId = currentUserId()
        const unsubscribe = session.subscribe(() => {
            const userId = currentUserId()
            if (previousUserId !== undefined && previousUserId !== userId) {
                const key = privateQueryKey(previousUserId)
                queryClient.removeQueries({ queryKey: key })

                const mutations = queryClient.getMutationCache()
                mutations.findAll({ mutationKey: key }).forEach((mutation) => mutations.remove(mutation))
            }
            previousUserId = userId
        })
        void session.restore()
        return unsubscribe
    }, [queryClient, session])

    return <AuthContext.Provider value={session}>{children}</AuthContext.Provider>
}

export function useAuth() {
    const session = useContext(AuthContext)
    if (!session) throw new Error('Для useAuth нужен AuthProvider.')

    const state = useSyncExternalStore(session.subscribe, session.getSnapshot)
    return { state, session }
}
