import { useCallback, useEffect, useState } from "react";
import api from "../services/api";
import { useToast } from "../hooks/useToast";
import { ROLE_REQUEST_STATUS } from "../services/config";

function formatDateTime(iso) {
  return iso ? new Date(iso).toLocaleString("sr-Latn-RS", { dateStyle: "medium", timeStyle: "short" }) : "";
}

/**
 * Zahtev za ulogu autora (#14), na profilu ribolovca: slanje zahteva i status poslednjeg zahteva.
 * `onRoleChanged` (async) ponovo ucitava profil kada je korisnik u medjuvremenu postao autor: server pri slanju
 * vrati `already_author` ili je poslednji zahtev `approved`. Profil sa ulogom autora vise ne prikazuje ovu karticu.
 */
export default function AuthorRequest({ onRoleChanged }) {
  const toast = useToast();
  const [request, setRequest] = useState(undefined); // undefined: ucitava se, null: nikad nije poslat
  const [error, setError] = useState(null);
  const [sending, setSending] = useState(false);

  const load = useCallback(async () => {
    setError(null);
    try {
      const { data } = await api.get("/role-requests/me");
      setRequest(data.request);
      // Zahtev je odobren posle ucitavanja profila: profil sa novom ulogom vise ne prikazuje ovu karticu.
      if (data.request?.status === ROLE_REQUEST_STATUS.APPROVED) await onRoleChanged();
    } catch (err) {
      if (err.status !== 401) setError(err.message);
    }
  }, [onRoleChanged]);

  useEffect(() => {
    load();
  }, [load]);

  const handleSend = async () => {
    setError(null);
    setSending(true);
    try {
      const { data } = await api.post("/role-requests");
      setRequest(data.request);
      toast.success("Zahtev za ulogu autora je poslat.");
    } catch (err) {
      if (err.code === "request_pending") {
        await load(); // zahtev je vec poslat (npr. iz drugog taba): status je dovoljan, bez poruke o gresci
        return;
      }
      if (err.code === "already_author") {
        toast.info(err.message);
        await onRoleChanged(); // dugme ostaje onemoguceno dok profil sa novom ulogom ne ukloni karticu
        return;
      }
      setError(err.message);
    } finally {
      setSending(false);
    }
  };

  const status = request ? request.status : null;
  const canSend = request !== undefined && status !== ROLE_REQUEST_STATUS.PENDING;

  return (
    <div className="card author-request">
      <h2>Uloga autora</h2>
      <p className="profile-meta">
        Autori mogu da objavljuju nove ribolovne lokacije. Ulogu dodeljuje administrator na osnovu vaseg zahteva,
        a o odluci cete dobiti imejl.
      </p>

      {request === undefined && !error && <p>Ucitavanje...</p>}

      {status === ROLE_REQUEST_STATUS.PENDING && (
        <p className="request-status request-status-pending" role="status">
          <strong>Zahtev ceka odluku administratora.</strong> Poslat {formatDateTime(request.created_at)}.
        </p>
      )}

      {status === ROLE_REQUEST_STATUS.REJECTED && (
        <div className="request-status request-status-rejected" role="status">
          <p>
            <strong>Poslednji zahtev je odbijen</strong> {formatDateTime(request.decided_at)}.
          </p>
          {request.rejection_reason && <p>Razlog: {request.rejection_reason}</p>}
        </div>
      )}

      {error && <p className="form-error" role="alert">{error}</p>}

      {canSend && (
        <button type="button" onClick={handleSend} disabled={sending}>
          {sending ? "Slanje..." : status === ROLE_REQUEST_STATUS.REJECTED ? "Posalji novi zahtev" : "Posalji zahtev"}
        </button>
      )}
      {request === undefined && error && (
        <button type="button" onClick={load}>Pokusaj ponovo</button>
      )}
    </div>
  );
}
