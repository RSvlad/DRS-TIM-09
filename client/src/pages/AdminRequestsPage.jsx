import { useCallback, useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import api from "../services/api";
import FormField from "../components/FormField";
import { useSocketConnected, useSocketEvent } from "../hooks/useSocketEvent";
import { useToast } from "../hooks/useToast";
import { ROLE_REQUEST_STATUS } from "../services/config";
import * as check from "../services/validation";

const PER_PAGE = 20;
const MAX_REASON_LENGTH = 1000; // isto kao MAX_REASON_LENGTH u engine/app/modules/role_requests/routes.py
const ALL = "all";

const STATUS_FILTERS = [
  { value: ROLE_REQUEST_STATUS.PENDING, label: "Na čekanju" },
  { value: ROLE_REQUEST_STATUS.APPROVED, label: "Odobreni" },
  { value: ROLE_REQUEST_STATUS.REJECTED, label: "Odbijeni" },
  { value: ALL, label: "Svi" },
];

const STATUS_LABELS = {
  [ROLE_REQUEST_STATUS.PENDING]: "Na čekanju",
  [ROLE_REQUEST_STATUS.APPROVED]: "Odobren",
  [ROLE_REQUEST_STATUS.REJECTED]: "Odbijen",
};

function formatDateTime(iso) {
  return iso ? new Date(iso).toLocaleString("sr-Latn-RS", { dateStyle: "medium", timeStyle: "short" }) : "";
}

function fullName(person) {
  return person ? `${person.first_name} ${person.last_name}` : "";
}

/** Status i strana su u adresi (?status=rejected&page=2); podrazumevano zahtevi na čekanju. */
function readParams(searchParams) {
  const page = Number.parseInt(searchParams.get("page"), 10);
  const status = searchParams.get("status");
  return {
    page: Number.isInteger(page) && page > 0 ? page : 1,
    status: STATUS_FILTERS.some((f) => f.value === status) ? status : ROLE_REQUEST_STATUS.PENDING,
  };
}

/** Potvrda odobravanja ili odbijanja (`decision.action` je "approve" ili "reject"; odbijanje traži razlog). */
function DecisionDialog({ decision, busy, error, onCancel, onConfirm }) {
  const dialogRef = useRef(null);
  const [reason, setReason] = useState("");
  const [reasonError, setReasonError] = useState(null);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (decision && !dialog.open) {
      setReason("");
      setReasonError(null);
      dialog.showModal();
    }
    if (!decision && dialog.open) dialog.close();
  }, [decision]);

  // Esc zatvara <dialog> sam; ovde se samo stanje uskladjuje (i ne zatvara se dok odluka traje).
  const handleCancel = (event) => {
    event.preventDefault();
    if (!busy) onCancel();
  };

  const rejecting = decision?.action === "reject";
  const serverReasonError = error?.details?.reason;

  const handleSubmit = (event) => {
    event.preventDefault();
    if (rejecting) {
      const message = check.text(reason, { max: MAX_REASON_LENGTH });
      setReasonError(message);
      if (message) {
        document.getElementById("reject-reason")?.focus();
        return;
      }
      onConfirm(reason.trim());
    } else {
      onConfirm();
    }
  };

  return (
    <dialog ref={dialogRef} className="dialog" aria-labelledby="decision-title" onCancel={handleCancel}>
      {decision && (
        <form onSubmit={handleSubmit} noValidate>
          <h2 id="decision-title">{rejecting ? "Odbijanje zahteva" : "Odobravanje zahteva"}</h2>
          <p>
            {rejecting ? "Odbijate" : "Odobravate"} zahtev za ulogu autora korisnika{" "}
            <strong>{fullName(decision.request.user)}</strong> (<span data-no-translate>{decision.request.user?.email}</span>).
          </p>
          {rejecting ? (
            <FormField
              name="reject-reason"
              label="Razlog odbijanja"
              error={reasonError || serverReasonError}
              hint={`Korisnik dobija razlog imejlom i vidi ga na profilu. Najviše ${MAX_REASON_LENGTH} karaktera.`}
            >
              {(props) => (
                <textarea
                  {...props}
                  rows={4}
                  maxLength={MAX_REASON_LENGTH}
                  value={reason}
                  onChange={(event) => setReason(event.target.value)}
                  autoFocus
                />
              )}
            </FormField>
          ) : (
            <p className="field-hint">Korisnik odmah dobija ulogu autora i imejl o odluci.</p>
          )}
          {error && !serverReasonError && <p className="form-error" role="alert">{error.message}</p>}
          <div className="dialog-actions">
            <button type="button" className="button-secondary" onClick={onCancel} disabled={busy}>
              Otkaži
            </button>
            <button type="submit" className={rejecting ? "button-danger" : undefined} disabled={busy}>
              {busy ? "Čuvanje..." : rejecting ? "Odbij zahtev" : "Odobri zahtev"}
            </button>
          </div>
        </form>
      )}
    </dialog>
  );
}

/**
 * Administrator: zahtevi za ulogu autora (#16), odobravanje i odbijanje uz razlog.
 * Novi zahtevi i odluke drugih administratora stižu preko WebSocket-a (#17), bez ručnog osvežavanja.
 */
export default function AdminRequestsPage() {
  const toast = useToast();
  const live = useSocketConnected();
  const [searchParams, setSearchParams] = useSearchParams();
  const { page, status } = readParams(searchParams);

  const [data, setData] = useState(null);
  const [loadError, setLoadError] = useState(null);
  const [loading, setLoading] = useState(false);
  const [decision, setDecision] = useState(null); // {action, request}
  const [deciding, setDeciding] = useState(false);
  const [decisionError, setDecisionError] = useState(null);
  const [newIds, setNewIds] = useState(() => new Set()); // zahtevi koji su stigli dok je stranica otvorena
  const loadId = useRef(0);
  // Zahtev o kom je odluceno u ovoj kartici: njegov dogadjaj već obradjuje confirmDecision. Ostale kartice
  // (i istog administratora) ga obradjuju normalno.
  const ownDecisionId = useRef(null);

  const load = useCallback(async () => {
    const id = ++loadId.current; // odgovor starijeg zahteva ne prepisuje noviji
    setLoading(true);
    setLoadError(null);
    try {
      const params = { page, per_page: PER_PAGE };
      if (status !== ALL) params.status = status;
      const { data: body } = await api.get("/role-requests", { params });
      if (id !== loadId.current) return;
      // Strana je prazna (npr. odluceno o poslednjem zahtevu na poslednjoj strani): idi na poslednju postojecu.
      if (body.requests.length === 0 && page > 1 && body.pages > 0) {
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
      if (id !== loadId.current) return;
      if (err.status !== 401) setLoadError(err.message); // 401: sesija je istekla, korisnik ide na prijavu
    } finally {
      if (id === loadId.current) setLoading(false);
    }
  }, [page, status, setSearchParams]);

  useEffect(() => {
    load();
  }, [load]);

  // --- WebSocket (#17) ---
  // Lista se ponovo učitava sa servera (a ne dopunjuje lokalno), da strane, ukupan broj i redosled ostanu tačni.
  const showsPending = status === ROLE_REQUEST_STATUS.PENDING || status === ALL;

  useSocketEvent("role_request_created", ({ request }) => {
    toast.info(`Nov zahtev za ulogu autora: ${fullName(request.user)}.`);
    setNewIds((current) => new Set(current).add(request.id));
    if (showsPending) load();
  });

  useSocketEvent("role_request_decided", ({ request }) => {
    if (request.id === ownDecisionId.current) return;
    if (decision && decision.request.id === request.id && !deciding) {
      setDecision(null);
      const verb = request.status === ROLE_REQUEST_STATUS.APPROVED ? "odobrio" : "odbio";
      const who = request.decided_by ? fullName(request.decided_by) : "Drugi administrator";
      toast.info(`${who} je već ${verb} zahtev korisnika ${fullName(request.user)}.`);
    }
    load();
  });

  // Posle prekida veze mogu da nedostaju dogadjaji, pa se lista osvežava pri ponovnom povezivanju.
  useSocketEvent("connect", () => load());

  function updateParams(changes) {
    const next = { page, status, ...changes };
    const params = {};
    if (next.status !== ROLE_REQUEST_STATUS.PENDING) params.status = next.status;
    if (next.page > 1) params.page = String(next.page);
    setSearchParams(params);
  }

  const openDecision = (action, request) => {
    setDecisionError(null);
    setDecision({ action, request });
  };

  const closeDecision = () => {
    if (!deciding) setDecision(null);
  };

  const confirmDecision = async (reason) => {
    const { action, request } = decision;
    ownDecisionId.current = request.id;
    setDeciding(true);
    setDecisionError(null);
    try {
      const { data: body } = action === "reject"
        ? await api.post(`/role-requests/${request.id}/reject`, { reason })
        : await api.post(`/role-requests/${request.id}/approve`);
      const name = fullName(request.user);
      toast.success(action === "reject" ? `Zahtev korisnika ${name} je odbijen.` : `Korisnik ${name} je sada autor.`);
      if (!body.email_queued) toast.error("Odluka je sačuvana, ali imejl korisniku trenutno nije moguće poslati.");
      setDecision(null);
      load();
    } catch (err) {
      if (err.code === "already_decided" || err.code === "request_not_found") {
        // Drugi administrator je već odlucio ili je nalog obrisan: samo osveži listu.
        toast.info(err.message);
        setDecision(null);
        load();
      } else if (err.status !== 401) {
        setDecisionError(err);
      }
    } finally {
      setDeciding(false);
    }
  };

  const showDecidedColumns = status !== ROLE_REQUEST_STATUS.PENDING;

  return (
    <section className="admin">
      <h1>Zahtevi za ulogu autora</h1>

      <div className="card admin-filters">
        <div className="field">
          <label htmlFor="requests-status">Status</label>
          <select
            id="requests-status"
            value={status}
            onChange={(event) => updateParams({ status: event.target.value, page: 1 })}
          >
            {STATUS_FILTERS.map((f) => <option key={f.value} value={f.value}>{f.label}</option>)}
          </select>
        </div>
        <div className="admin-filter-actions">
          <button type="button" className="button-secondary" onClick={load} disabled={loading}>Osveži</button>
        </div>
        <p className={`live-status${live ? " live-status-on" : ""}`} role="status">
          {live ? "Novi zahtevi se prikazuju automatski." : "Automatsko ažuriranje nije dostupno; koristite Osveži."}
        </p>
      </div>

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
              ? (status === ROLE_REQUEST_STATUS.PENDING ? "Nema zahteva koji čekaju odluku." : "Nema zahteva.")
              : `Ukupno zahteva: ${data.total}`}
          </p>

          {data.requests.length > 0 && (
            <div className="table-wrap" aria-busy={loading}>
              <table className="table">
                <thead>
                  <tr>
                    <th scope="col">Korisnik</th>
                    <th scope="col">Imejl</th>
                    <th scope="col">Poslat</th>
                    {showDecidedColumns && <th scope="col">Status</th>}
                    {showDecidedColumns && <th scope="col">Odluka</th>}
                    <th scope="col"><span className="visually-hidden">Akcije</span></th>
                  </tr>
                </thead>
                <tbody>
                  {data.requests.map((r) => (
                    <tr key={r.id}>
                      <td>{fullName(r.user)}</td>
                      <td className="table-email" data-no-translate>{r.user?.email}</td>
                      <td>
                        {formatDateTime(r.created_at)}
                        {newIds.has(r.id) && r.status === ROLE_REQUEST_STATUS.PENDING && (
                          <> <span className="badge badge-new">Novo</span></>
                        )}
                      </td>
                      {showDecidedColumns && (
                        <td>
                          <span className={`badge badge-${r.status}`}>{STATUS_LABELS[r.status] || r.status}</span>
                        </td>
                      )}
                      {showDecidedColumns && (
                        <td className="request-decision">
                          {r.decided_at && (
                            <>
                              {formatDateTime(r.decided_at)}
                              {r.decided_by && <span className="field-hint"> ({fullName(r.decided_by)})</span>}
                            </>
                          )}
                          {r.rejection_reason && <p className="request-reason">Razlog: {r.rejection_reason}</p>}
                        </td>
                      )}
                      <td className="table-actions">
                        {r.status === ROLE_REQUEST_STATUS.PENDING && (
                          <>
                            <button
                              type="button"
                              className="button-small"
                              onClick={() => openDecision("approve", r)}
                              aria-label={`Odobri zahtev korisnika ${fullName(r.user)}`}
                            >
                              Odobri
                            </button>{" "}
                            <button
                              type="button"
                              className="button-danger button-small"
                              onClick={() => openDecision("reject", r)}
                              aria-label={`Odbij zahtev korisnika ${fullName(r.user)}`}
                            >
                              Odbij
                            </button>
                          </>
                        )}
                      </td>
                    </tr>
                  ))}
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

      <DecisionDialog
        decision={decision}
        busy={deciding}
        error={decisionError}
        onCancel={closeDecision}
        onConfirm={confirmDecision}
      />
    </section>
  );
}
