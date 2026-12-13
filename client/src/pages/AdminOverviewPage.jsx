import { useCallback, useEffect, useRef, useState } from "react";
import api from "../services/api";
import { useToast } from "../hooks/useToast";

// Stanja posla, kao STATUS_* u engine/app/reports/__init__.py.
const REPORT_STATUS = { QUEUED: "queued", RUNNING: "running", DONE: "done", FAILED: "failed" };
const POLL_MS = 1000;
// Ako worker ne preuzme posao za ovo vreme, verovatno ne radi (servis `reporter`); korisnik moze da proba ponovo.
const GIVE_UP_MS = 60000;

function formatNumber(value) {
  return value === null || value === undefined ? "—" : value.toLocaleString("sr-Latn-RS");
}

function StatCard({ label, value, hint }) {
  return (
    <div className="stat-card">
      <span className="stat-label">{label}</span>
      <span className="stat-value">{formatNumber(value)}</span>
      {hint && <span className="field-hint">{hint}</span>}
    </div>
  );
}

function reportFilename() {
  const now = new Date();
  const pad = (n) => String(n).padStart(2, "0");
  return `izvestaj-${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}-${pad(now.getHours())}${pad(now.getMinutes())}.pdf`;
}

function saveBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export default function AdminOverviewPage() {
  const toast = useToast();
  const [stats, setStats] = useState(null);
  const [statsError, setStatsError] = useState(null);
  const [report, setReport] = useState(null); // {id, status, error}
  const [reportError, setReportError] = useState(null);
  const [busy, setBusy] = useState(false);
  const pollTimer = useRef(null);
  const mounted = useRef(true);

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      clearTimeout(pollTimer.current);
    };
  }, []);

  const loadStats = useCallback(async () => {
    setStatsError(null);
    try {
      const { data } = await api.get("/admin/stats");
      if (mounted.current) setStats(data);
    } catch (err) {
      if (mounted.current && err.status !== 401) setStatsError(err.message);
    }
  }, []);

  useEffect(() => {
    loadStats();
  }, [loadStats]);

  const download = useCallback(async (id) => {
    try {
      const response = await api.get(`/admin/reports/${id}/pdf`, { responseType: "blob" });
      saveBlob(response.data, reportFilename());
    } catch (err) {
      if (err.status === 401 || !mounted.current) return;
      if (err.status === 404) setReport(null); // izvestaj je istekao; treba napraviti novi
      setReportError(err.message);
    }
  }, []);

  const poll = useCallback((id, startedAt) => {
    pollTimer.current = setTimeout(async () => {
      try {
        const { data } = await api.get(`/admin/reports/${id}`);
        if (!mounted.current) return;
        const job = data.report;
        setReport(job);
        if (job.status === REPORT_STATUS.DONE) {
          setBusy(false);
          toast.success("Izvestaj je spreman.");
          download(id);
        } else if (job.status === REPORT_STATUS.FAILED) {
          setBusy(false);
          setReportError(job.error || "Izvestaj nije napravljen.");
        } else if (Date.now() - startedAt > GIVE_UP_MS) {
          setBusy(false);
          setReportError(
            job.status === REPORT_STATUS.QUEUED
              ? "Izvestaj je i dalje u redu: servis za izvestaje trenutno ne radi. Pokusajte ponovo kasnije."
              : "Izvestaj se pravi duze nego obicno. Pokusajte ponovo."
          );
        } else {
          poll(id, startedAt);
        }
      } catch (err) {
        if (!mounted.current) return;
        setBusy(false);
        if (err.status !== 401) setReportError(err.message);
      }
    }, POLL_MS);
  }, [download, toast]);

  const generate = async () => {
    clearTimeout(pollTimer.current);
    setBusy(true);
    setReportError(null);
    try {
      const { data } = await api.post("/admin/reports");
      if (!mounted.current) return;
      setReport(data.report);
      poll(data.report.id, Date.now());
    } catch (err) {
      if (!mounted.current) return;
      setBusy(false);
      if (err.status !== 401) setReportError(err.message);
    }
    loadStats(); // brojke na stranici odgovaraju trenutku pravljenja izvestaja
  };

  const statusText = {
    [REPORT_STATUS.QUEUED]: "Izvestaj ceka u redu...",
    [REPORT_STATUS.RUNNING]: "Izvestaj se pravi...",
  };

  const users = stats?.users;
  const locationsTotal = stats?.locations?.total;

  return (
    <section className="admin">
      <h1>Pregled platforme</h1>

      {statsError && (
        <div>
          <p className="form-error" role="alert">{statsError}</p>
          <button type="button" onClick={loadStats}>Pokusaj ponovo</button>
        </div>
      )}
      {!statsError && !stats && <p>Ucitavanje...</p>}

      {users && (
        <div className="stat-grid" aria-live="polite">
          <StatCard label="Ukupno korisnika" value={users.total} hint="Autori i ribolovci" />
          <StatCard label="Autori" value={users.autor} />
          <StatCard label="Ribolovci" value={users.ribolovac} />
          <StatCard
            label="Ukupno lokacija"
            value={locationsTotal}
            hint={locationsTotal === null ? "Jos nije dostupno" : null}
          />
        </div>
      )}

      <div className="card">
        <h2>PDF izvestaj</h2>
        <p className="profile-meta report-intro">
          Top pet autora po prosecnoj oceni lokacija, najcesce ulovljena vrsta ribe i ukupan broj ulova.
          Izvestaj se pravi u zasebnom procesu i preuzima se automatski kada bude spreman.
        </p>
        {reportError && <p className="form-error" role="alert">{reportError}</p>}
        {busy && report && statusText[report.status] && (
          <p className="field-hint" role="status">{statusText[report.status]}</p>
        )}
        <div className="admin-filter-actions">
          <button type="button" onClick={generate} disabled={busy}>
            {busy ? "Pravljenje..." : "Napravi izvestaj"}
          </button>
          {!busy && report?.status === REPORT_STATUS.DONE && (
            <button type="button" className="button-secondary" onClick={() => download(report.id)}>
              Preuzmi ponovo
            </button>
          )}
        </div>
      </div>
    </section>
  );
}
