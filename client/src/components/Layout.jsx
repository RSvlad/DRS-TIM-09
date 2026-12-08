import { Link, NavLink, Outlet, useNavigate } from "react-router-dom";
import { useAuth } from "../hooks/useAuth";
import { useTheme } from "../hooks/useTheme";
import { ROLES } from "../services/config";

export default function Layout() {
  const { user, role, isAuthenticated, logout } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const navigate = useNavigate();

  const handleLogout = async () => {
    await logout();
    navigate("/");
  };

  return (
    <>
      <header className="header">
        <Link to="/" className="brand">Ribolov</Link>
        <nav className="nav" aria-label="Glavna navigacija">
          <NavLink to="/" end>Pocetna</NavLink>
          {isAuthenticated && <NavLink to="/profil">Profil</NavLink>}
          {role === ROLES.ADMINISTRATOR && <NavLink to="/admin">Administracija</NavLink>}
        </nav>
        <div className="session">
          <button
            type="button"
            className="theme-toggle"
            onClick={toggleTheme}
            aria-pressed={theme === "dark"}
          >
            {theme === "dark" ? "Svetli rezim" : "Tamni rezim"}
          </button>
          {isAuthenticated ? (
            <>
              <span className="session-name">{user.first_name} {user.last_name}</span>
              <button type="button" onClick={handleLogout}>Odjava</button>
            </>
          ) : (
            <>
              <Link to="/login">Prijava</Link>
              <Link to="/register" className="button-link">Registracija</Link>
            </>
          )}
        </div>
      </header>
      <main className="main">
        <Outlet />
      </main>
    </>
  );
}
