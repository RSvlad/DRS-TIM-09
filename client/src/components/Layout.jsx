import { Link, NavLink, Outlet, useNavigate } from "react-router-dom";
import { useAuth } from "../hooks/useAuth";
import { useTheme } from "../hooks/useTheme";
import { useScript } from "../hooks/useScript";
import CatchNotifications from "./CatchNotifications";
import ScriptTranslator from "./ScriptTranslator";
import { ROLES, assetUrl } from "../services/config";

export default function Layout() {
  const { user, role, isAuthenticated, logout } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const { script, toggleScript } = useScript();
  const navigate = useNavigate();

  const handleLogout = async () => {
    await logout();
    navigate("/");
  };

  return (
    <>
      {isAuthenticated && <CatchNotifications />}
      <ScriptTranslator script={script} />
      <header className="header">
        <Link to="/" className="brand">Ribolov</Link>
        <nav className="nav" aria-label="Glavna navigacija">
          <NavLink to="/" end>Početna</NavLink>
          <NavLink to="/locations">Lokacije</NavLink>
          {(role === ROLES.RIBOLOVAC || role === ROLES.AUTOR) && <NavLink to="/ulovi">Moji ulovi</NavLink>}
          {isAuthenticated && <NavLink to="/omiljene">Omiljene</NavLink>}
          {isAuthenticated && <NavLink to="/profil">Profil</NavLink>}
          {role === ROLES.ADMINISTRATOR && <NavLink to="/admin" end>Administracija</NavLink>}
          {role === ROLES.ADMINISTRATOR && <NavLink to="/admin/zahtevi">Zahtevi</NavLink>}
          {role === ROLES.ADMINISTRATOR && <NavLink to="/admin/pregled">Pregled</NavLink>}
        </nav>
        <div className="session">
          <button
            type="button"
            className="theme-toggle"
            onClick={toggleTheme}
          >
            {theme === "dark" ? "Svetli režim" : "Tamni režim"}
          </button>
          <button
            type="button"
            className="theme-toggle"
            onClick={toggleScript}
            aria-pressed={script === "cyrillic"}
          >
            {script === "cyrillic" ? "Latinica" : "Ćirilica"}
          </button>
          {isAuthenticated ? (
            <>
              <Link to="/profil" className="session-user">
                {user.image_url && <img className="avatar" src={assetUrl(user.image_url)} alt="" />}
                <span className="session-name">{user.first_name} {user.last_name}</span>
              </Link>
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
