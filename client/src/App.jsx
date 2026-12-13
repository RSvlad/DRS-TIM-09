import { Route, Routes } from "react-router-dom";
import Layout from "./components/Layout";
import ProtectedRoute from "./components/ProtectedRoute";
import { ROLES } from "./services/config";
import HomePage from "./pages/HomePage";
import LoginPage from "./pages/LoginPage";
import RegisterPage from "./pages/RegisterPage";
import ProfilePage from "./pages/ProfilePage";
import AdminUsersPage from "./pages/AdminUsersPage";
import AdminRequestsPage from "./pages/AdminRequestsPage";
import AdminOverviewPage from "./pages/AdminOverviewPage";
import ForbiddenPage from "./pages/ForbiddenPage";
import NotFoundPage from "./pages/NotFoundPage";

// Novu stranicu dodati ovde. Placeholder-e zamenjuju zadaci navedeni u svakom redu.
export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route path="/" element={<HomePage />} />
        <Route path="/login" element={<LoginPage />} />
        <Route path="/register" element={<RegisterPage />} />

        {/* Samo prijavljeni korisnici */}
        <Route element={<ProtectedRoute />}>
          <Route path="/profil" element={<ProfilePage />} />
        </Route>

        {/* Samo administrator */}
        <Route element={<ProtectedRoute roles={[ROLES.ADMINISTRATOR]} />}>
          <Route path="/admin" element={<AdminUsersPage />} />
          <Route path="/admin/zahtevi" element={<AdminRequestsPage />} />
          <Route path="/admin/pregled" element={<AdminOverviewPage />} />
        </Route>

        <Route path="/zabranjeno" element={<ForbiddenPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
}
