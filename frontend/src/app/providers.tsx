import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { ConfigProvider } from 'antd'
import ruRU from 'antd/locale/ru_RU'
import { useMemo } from 'react'
import type { ReactNode } from 'react'
import { AuthProvider } from '../features/auth/AuthProvider'
import { createAntdTheme } from './theme'

const queryClient = new QueryClient({
    defaultOptions: {
        queries: {
            retry: false,
            staleTime: 30_000,
            refetchOnWindowFocus: false,
        },
    },
})

export function AppProviders({ children }: { children: ReactNode }) {
    const theme = useMemo(
        () => createAntdTheme(getComputedStyle(document.documentElement)),
        [],
    )

    return (
        <ConfigProvider locale={ruRU} theme={theme}>
            <QueryClientProvider client={queryClient}>
                <AuthProvider>{children}</AuthProvider>
            </QueryClientProvider>
        </ConfigProvider>
    )
}
