import { Spin, Typography } from 'antd'
import { Navigate, Outlet, useLocation } from 'react-router-dom'
import { useAuth } from './AuthProvider'

function RestoringSession() {
    return (
        <div className="auth-pending" role="status">
            <Spin />
            <Typography.Text>Восстанавливаем сессию…</Typography.Text>
        </div>
    )
}

export function RequireAuth() {
    const { state } = useAuth()
    const { pathname, search, hash } = useLocation()

    if (state.status === 'restoring') return <RestoringSession />
    if (state.status === 'anonymous') {
        return <Navigate to="/login" state={{ returnTo: `${pathname}${search}${hash}` }} replace />
    }
    return <Outlet />
}

export function GuestRoutes() {
    const { state } = useAuth()
    const { state: navigationState } = useLocation()
    const { returnTo } = navigationState ?? {}
    const returnPath = /^\/(?:library|recommendations|(?:books|reader)\/[0-9]+|admin(?:\/(?:authors|categories|books(?:\/(?:new|[0-9]+\/edit))?))?)\/?(?:[?#]|$)/;
    const destination = typeof returnTo === 'string' && returnPath.test(returnTo)
        ? returnTo
        : '/profile';

    if (state.status === 'restoring') return <RestoringSession />
    if (state.status === 'authenticated') return <Navigate to={destination} replace />
    return <Outlet />
}
