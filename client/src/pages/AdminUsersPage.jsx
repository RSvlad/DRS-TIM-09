import { useCallback, useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import api from "../services/api";
import { useAuth } from "../hooks/useAuth";
import { useToast } from "../hooks/useToast";
import { ROLES, ROLE_LABELS, assetUrl } from "../services/config";

const PER_PAGE = 20;
const MAX_QUERY_LENGTH = 100; // isto kao MAX_QUERY_LENGTH u engine/app/modules/admin/routes.py

function formatDate(iso) {
  return iso ? new Date(iso).toLocaleDateString("sr-Latn-RS") : "";
}

/** Strana, uloga i pretraga su u adresi (?page=2&role=autor&q=...), pa rade nazad/napred i osvežavanje. */
function readParams(searchParams) {
  const page = Number.parseInt(searchParams.get("page"), 10);
  const role = searchParams.get("role") || "";
  return {
    page: Number.isInteger(page) && page > 0 ? page : 1,
    role: Object.values(ROLES).includes(role) ? role : "",
    q: (searchParams.get("q") || "").slice(0, MAX_QUERY_LENGTH),
  };
}

/** Zasto nalog ne može da se obriše (isto pravilo kao u engine-u), ili null ako može. */
function deleteBlockedReason(user, me) {
  if (user.id === me.id) return "Ne možete obrisati sopstveni nalog.";
  if (user.role === ROLES.ADMINISTRATOR) return "Nalog administratora ne može da se obriše.";
  return null;
}

function ConfirmDeleteDialog({ user, busy, error, onCancel, onConfirm }) {
  const dialogRef = useRef(null);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (user && !dialog.open) dialog.showModal();
    if (!user && dialog.open) dialog.close();
  }, [user]);

  // Esc zatvara <dialog> sam; ovde se samo stanje uskladjuje (i ne zatvara se dok brisanje traje).
  const handleCancel = (event) => {
    event.preventDefault();
    if (!busy) onCancel();
  };

  return (
    <dialog ref={dialogRef} className="dialog" aria-labelledby="delete-title" onCancel={handleCancel}>
      {user && (
        <>
          <h2 id="delete-title">Brisanje naloga</h2>
          <p>
            Da li ste sigurni da želite da obrišete nalog korisnika{" "}
            <strong>{user.first_name} {user.last_name}</strong> (<span data-no-translate>{user.email}</span>)?
          </p>
          <p className="field-hint">Brišu se i svi podaci ovog korisnika. Ova akcija ne može da se opozove.</p>
          {error && <p className="form-error" role="alert">{error}</p>}
          <div className="dialog-actions">
            <button type="button" className="button-secondary" onClick={onCancel} disabled={busy} autoFocus>
              Otkaži
            </button>
            <button type="button" className="button-danger" onClick={onConfirm} disabled={busy}>
              {busy ? "Brisanje..." : "Obriši nalog"}
            </button>
          </div>
        </>
      )}
    </dialog>
  );
}

export default function AdminUsersPage() {
  const { user: me } = useAuth();
  const toast = useToast();
  const [searchParams, setSearchParams] = useSearchParams();
  const { page, role, q } = readParams(searchParams);

  const [data, setData] = useState(null);
  const [loadError, setLoadError] = useState(null);
  const [loading, setLoading] = useState(false);
  const [search, setSearch] = useState(q);
  const [toDelete, setToDelete] = useState(null);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState(null);
  const requestId = useRef(0);

  // Polje pretrage prati adresu (npr. posle dugmeta nazad).
  useEffect(() => {
    setSearch(q);
  }, [q]);

  const load = useCallback(async () => {
    const id = ++requestId.current; // odgovor starijeg zahteva ne prepisuje noviji
    setLoading(true);
    setLoadError(null);
    try {
      const params = { page, per_page: PER_PAGE };
      if (role) params.role = role;
      if (q) params.q = q;
      const { data: body } = await api.get("/admin/users", { params });
      if (id !== requestId.current) return;
      // Strana je prazna (npr. obrisan poslednji korisnik na poslednjoj strani): idi na poslednju postojecu.
      if (body.users.length === 0 && page > 1 && body.pages > 0) {
        setSearchParams((current) => {
          const next = new URLSearchParams(current);
          if (body.pages > 1) next.set("page", String(body.pages));
          else next.delete("page");
          return next;
        }, { replace: true });
        return;
      }
      setData(body);
    } catch (err) {
      if (id !== requestId.current) return;
      if (err.status !== 401) setLoadError(err.message); // 401: sesija je istekla, korisnik ide na prijavu
    } finally {
      if (id === requestId.current) setLoading(false);
    }
  }, [page, role, q, setSearchParams]);

  useEffect(() => {
    load();
  }, [load]);

  function updateParams(changes) {
    const next = { page, role, q, ...changes };
    const params = {};
    if (next.page > 1) params.page = String(next.page);
    if (next.role) params.role = next.role;
    if (next.q) params.q = next.q;
    setSearchParams(params);
  }

  const handleRoleChange = (event) => updateParams({ role: event.target.value, page: 1 });

  const handleSearch = (event) => {
    event.preventDefault();
    updateParams({ q: search.trim().slice(0, MAX_QUERY_LENGTH), page: 1 });
  };

  const handleClear = () => {
    setSearch("");
    updateParams({ q: "", role: "", page: 1 });
  };

  const openDelete = (user) => {
    setDeleteError(null);
    setToDelete(user);
  };

  const closeDelete = () => {
    if (!deleting) setToDelete(null);
  };

  const confirmDelete = async () => {
    setDeleting(true);
    setDeleteError(null);
    try {
      await api.delete(`/admin/users/${toDelete.id}`);
      toast.success(`Nalog korisnika ${toDelete.first_name} ${toDelete.last_name} je obrisan.`);
      setToDelete(null);
      load();
    } catch (err) {
      if (err.status === 404) {
        // Već obrisan (npr. drugi administrator): samo osveži listu.
        toast.info("Nalog je već obrisan.");
        setToDelete(null);
        load();
      } else if (err.status !== 401) {
        setDeleteError(err.message);
      }
    } finally {
      setDeleting(false);
    }
  };

  const filtered = Boolean(role || q);

  return (
    <section className="admin">
      <h1>Korisnici</h1>

      <form className="card admin-filters" onSubmit={handleSearch} role="search">
        <div className="field">
          <label htmlFor="admin-q">Pretraga</label>
          <input
            id="admin-q"
            type="search"
            placeholder="Ime, prezime ili imejl"
            maxLength={MAX_QUERY_LENGTH}
            value={search}
            onChange={(event) => setSearch(event.target.value)}
          />
        </div>
        <div className="field">
          <label htmlFor="admin-role">Uloga</label>
          <select id="admin-role" value={role} onChange={handleRoleChange}>
            <option value="">Sve uloge</option>
            {Object.values(ROLES).map((r) => <option key={r} value={r}>{ROLE_LABELS[r]}</option>)}
          </select>
        </div>
        <div className="admin-filter-actions">
          <button type="submit">Pretraži</button>
          {filtered && <button type="button" className="button-secondary" onClick={handleClear}>Poništi</button>}
        </div>
      </form>

      {loadError && (
        <div>
          <p className="form-error" role="alert">{loadError}</p>
          <button type="button" onClick={load}>Pokušaj ponovo</button>
        </div>
      )}

      {!loadError && !data && <p>Učitavanje...</p>}

      {!loadError && data && (
        <>
          <p className="admin-count" aria-live="polite">
            {data.total === 0
              ? (filtered ? "Nema korisnika koji odgovaraju pretraži." : "Nema korisnika.")
              : `Ukupno korisnika: ${data.total}`}
          </p>

          {data.users.length > 0 && (
            <div className="table-wrap" aria-busy={loading}>
              <table className="table">
                <thead>
                  <tr>
                    <th scope="col">Korisnik</th>
                    <th scope="col">Imejl</th>
                    <th scope="col">Uloga</th>
                    <th scope="col">Registrovan</th>
                    <th scope="col"><span className="visually-hidden">Akcije</span></th>
                  </tr>
                </thead>
                <tbody>
                  {data.users.map((u) => {
                    const blocked = deleteBlockedReason(u, me);
                    return (
                      <tr key={u.id}>
                        <td>
                          <span className="table-user">
                            {u.image_url ? (
                              <img className="avatar" src={assetUrl(u.image_url)} alt="" />
                            ) : (
                              <span className="avatar avatar-initials avatar-small" aria-hidden="true">
                                {`${u.first_name[0] || ""}${u.last_name[0] || ""}`.toUpperCase()}
                              </span>
                            )}
                            {u.first_name} {u.last_name}
                            {u.id === me.id && <span className="badge">vi</span>}
                          </span>
                        </td>
                        <td className="table-email" data-no-translate>{u.email}</td>
                        <td>{ROLE_LABELS[u.role] || u.role}</td>
                        <td>{formatDate(u.created_at)}</td>
                        <td className="table-actions">
                          {blocked ? (
                            <span className="field-hint" title={blocked}>—</span>
                          ) : (
                            <button
                              type="button"
                              className="button-danger button-small"
                              onClick={() => openDelete(u)}
                              aria-label={`Obriši nalog ${u.first_name} ${u.last_name}`}
                            >
                              Obriši
                            </button>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}

          {data.pages > 1 && (
            <nav className="pagination" aria-label="Strane">
              <button
                type="button"
                className="button-secondary"
                onClick={() => updateParams({ page: page - 1 })}
                disabled={page <= 1 || loading}
              >
                Prethodna
              </button>
              <span>Strana {page} od {data.pages}</span>
              <button
                type="button"
                className="button-secondary"
                onClick={() => updateParams({ page: page + 1 })}
                disabled={page >= data.pages || loading}
              >
                Sledeća
              </button>
            </nav>
          )}
        </>
      )}

      <ConfirmDeleteDialog
        user={toDelete}
        busy={deleting}
        error={deleteError}
        onCancel={closeDelete}
        onConfirm={confirmDelete}
      />
    </section>
  );
}
