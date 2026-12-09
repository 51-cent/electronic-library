import { Layout as AntLayout, Typography } from 'antd'
import { Link, NavLink, Outlet, ScrollRestoration } from 'react-router-dom'
import { Icons } from '../components/Icons'
import { useAuth } from '../features/auth/AuthProvider'

export function Layout() {
    const { state } = useAuth()

    return (
        <AntLayout className="app-shell">
            <AntLayout.Header className="site-header">
                <Link to="/books" className="site-header__brand">
                    <Icons type="logo" />
                    <Typography.Text className="site-header__brand-name">Электронная библиотека</Typography.Text>
                </Link>
                <nav className="site-header__nav" aria-label="Основная навигация">
                    <NavLink to="/books" className="site-header__link">Каталог</NavLink>
                    {state.status === 'anonymous' && <NavLink to="/login" className="site-header__link">Войти</NavLink>}
                    {state.status === 'authenticated' && (
                        <>
                            <NavLink to="/library" className="site-header__link">Мои книги</NavLink>
                            <NavLink to="/recommendations" className="site-header__link">Рекомендации</NavLink>
                            {state.user.role === 'admin' && (
                                <NavLink to="/admin" className="site-header__link">Управление</NavLink>
                            )}
                            <NavLink to="/profile" className="site-header__link">Профиль</NavLink>
                        </>
                    )}
                </nav>
            </AntLayout.Header>

            <AntLayout.Content className="main-content">
                <Outlet />
            </AntLayout.Content>

            <AntLayout.Footer className="site-footer">
                <Link to="/status" className="site-footer__link">Состояние сервиса</Link>
            </AntLayout.Footer>
            <ScrollRestoration />
        </AntLayout>
    )
}
