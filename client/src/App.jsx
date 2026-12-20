import { Route, Routes, useParams } from "react-router-dom";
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
import LocationsPage from "./pages/LocationsPage";
import LocationDetailPage from "./pages/LocationDetailPage";
import LocationFormPage from "./pages/LocationFormPage";
import CatchLogPage from "./pages/CatchLogPage";
import FavoritesPage from "./pages/FavoritesPage";
import AuthorProfilePage from "./pages/AuthorProfilePage";

// `key` po lokaciji: prelaz izmena <-> nova lokacija ne prenosi stanje forme.
function LocationForm() {
  const { id } = useParams();
  return <LocationFormPage key={id ?? "new"} />;
}

// key po autoru: prelaz sa profila na profil drugog autora ne prenosi stanje stranice.
function AuthorProfile() {
  const { id } = useParams();
  return <AuthorProfilePage key={id} />;
}

// Novu stranicu dodati ovde. Placeholder-e zamenjuju zadaci navedeni u svakom redu.
export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route path="/" element={<HomePage />} />
        <Route path="/login" element={<LoginPage />} />
        <Route path="/register" element={<RegisterPage />} />

        <Route path="/locations" element={<LocationsPage />} />
        <Route path="/locations/:id" element={<LocationDetailPage />} />
        <Route path="/autori/:id" element={<AuthorProfile />} />

        {/* Samo autor */}
        <Route element={<ProtectedRoute roles={[ROLES.AUTOR]} />}>
          <Route path="/locations/new" element={<LocationForm />} />
          <Route path="/locations/:id/edit" element={<LocationForm />} />
        </Route>

        {/* Samo prijavljeni korisnici */}
        <Route element={<ProtectedRoute />}>
          <Route path="/profil" element={<ProfilePage />} />
          <Route path="/omiljene" element={<FavoritesPage />} />
        </Route>

        <Route element={<ProtectedRoute roles={[ROLES.RIBOLOVAC, ROLES.AUTOR]} />}>
          <Route path="/ulovi" element={<CatchLogPage />} />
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
