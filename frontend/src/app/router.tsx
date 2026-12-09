import { createBrowserRouter, Navigate } from 'react-router-dom'
import { GuestRoutes, RequireAuth } from '../features/auth/AuthRoutes'
import { Layout } from '../pages/Layout'
import { NotFoundPage } from '../pages/NotFoundPage'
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
                ],
            },
            { path: '*', element: <NotFoundPage /> },
        ],
    },
])
