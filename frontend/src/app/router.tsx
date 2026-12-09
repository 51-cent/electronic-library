import { createBrowserRouter, Navigate } from 'react-router-dom'
import { GuestRoutes, RequireAuth } from '../features/auth/AuthRoutes'
import { Layout } from '../pages/Layout'
import { NotFoundPage } from '../pages/NotFoundPage'
import { StatusPage } from '../pages/StatusPage';
import { AdminBookEditorPage } from '../pages/admin/AdminBookEditorPage';
import { AdminBooksPage } from '../pages/admin/AdminBooksPage';
import { AdminDirectoriesPage } from '../pages/admin/AdminDirectoriesPage';
import { AdminLayout } from '../pages/admin/AdminLayout';
import { LoginPage } from '../pages/auth/LoginPage'
import { ProfilePage } from '../pages/auth/ProfilePage'
import { RegisterPage } from '../pages/auth/RegisterPage'
import { BookPage } from '../pages/catalog/BookPage'
import { CatalogPage } from '../pages/catalog/CatalogPage'
import { LibraryPage } from '../pages/library/LibraryPage'
import { ReaderPage } from '../pages/reader/ReaderPage';
import { RecommendationsPage } from '../pages/recommendations/RecommendationsPage';

export const router = createBrowserRouter([
    {
        element: <Layout />,
        children: [
            { index: true, element: <Navigate to="/books" replace /> },
            { path: 'books', element: <CatalogPage /> },
            { path: 'books/:id', element: <BookPage /> },
            { path: 'status', element: <StatusPage /> },
            {
                element: <GuestRoutes />,
                children: [
                    { path: 'login', element: <LoginPage /> },
                    { path: 'register', element: <RegisterPage /> },
                ],
            },
            {
                element: <RequireAuth />,
                children: [
                    { path: 'profile', element: <ProfilePage /> },
                    { path: 'library', element: <LibraryPage /> },
                    { path: 'recommendations', element: <RecommendationsPage /> },
                    { path: 'reader/:id', element: <ReaderPage /> },
                    {
                        path: 'admin',
                        element: <AdminLayout />,
                        children: [
                            { index: true, element: <Navigate to="/admin/books" replace /> },
                            { path: 'books', element: <AdminBooksPage /> },
                            { path: 'books/new', element: <AdminBookEditorPage /> },
                            { path: 'books/:id/edit', element: <AdminBookEditorPage editing /> },
                            { path: 'authors', element: <AdminDirectoriesPage key="authors" directory="authors" /> },
                            { path: 'categories', element: <AdminDirectoriesPage key="categories" directory="categories" /> },
                        ],
                    },
                ],
            },
            { path: '*', element: <NotFoundPage /> },
        ],
    },
])
