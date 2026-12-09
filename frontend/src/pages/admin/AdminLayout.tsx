import { Alert } from 'antd';
import { NavLink, Outlet } from 'react-router-dom';
import { useAuth } from '../../features/auth/AuthProvider';

export function AdminLayout() {
    const { state } = useAuth();

    if (state.status !== 'authenticated') return null;
    if (state.user.role !== 'admin') {
        return (
            <Alert
                type="warning"
                showIcon
                title="Доступ запрещён"
                description="Управление каталогом доступно администратору."
            />
        );
    }

    return (
        <div className="admin-layout">
            <nav className="admin-layout__nav" aria-label="Управление каталогом">
                <NavLink to="/admin/books" className="site-header__link">Книги</NavLink>
                <NavLink to="/admin/authors" className="site-header__link">Авторы</NavLink>
                <NavLink to="/admin/categories" className="site-header__link">Категории</NavLink>
            </nav>
            <Outlet />
        </div>
    );
}

