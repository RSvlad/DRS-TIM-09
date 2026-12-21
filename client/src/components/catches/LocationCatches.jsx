import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import api from "../../services/api";
import { useAuth } from "../../hooks/useAuth";
import { useToast } from "../../hooks/useToast";
import { ROLES, assetUrl } from "../../services/config";
import { formatDay, formatLength, formatWeight } from "../../services/locations";
import CatchEntryForm from "./CatchEntryForm";

const PER_PAGE = 10;

function CatchDetails({ item }) {
  return (
    <article className="location-card catch-card">
      {item.image_url && <img className="catch-image" src={assetUrl(item.image_url)} alt={`Ulov: ${item.species.name}`} />}
      <div className="location-card-body">
        <strong>{item.species.name}</strong>
        <p>{formatWeight(item.weight_kg)} · {formatLength(item.length_cm)} · {formatDay(item.caught_on)}</p>
        <p>Zabelezio: {item.user.first_name} {item.user.last_name}</p>
      </div>
    </article>
  );
}

/** Javni rekord i lista ulova na lokaciji. */
export default function LocationCatches({ locationId }) {
  const { role } = useAuth();
  const toast = useToast();
  const [page, setPage] = useState(1);
  const [revision, setRevision] = useState(0);
  const [record, setRecord] = useState(null);
  const [recordState, setRecordState] = useState("loading");
  const [list, setList] = useState(null);
  const [listState, setListState] = useState("loading");

  useEffect(() => {
    let cancelled = false;
    setRecordState("loading");
    setListState("loading");
    api.get(`/locations/${locationId}/catches/record`)
      .then(({ data }) => {
        if (!cancelled) { setRecord(data.record); setRecordState("ready"); }
      })
      .catch(() => { if (!cancelled) setRecordState("error"); });
    api.get(`/locations/${locationId}/catches`, { params: { page, per_page: PER_PAGE } })
      .then(({ data }) => {
        if (!cancelled) { setList(data); setListState("ready"); }
      })
      .catch(() => { if (!cancelled) setListState("error"); });
    return () => { cancelled = true; };
  }, [locationId, page, revision]);

  const refresh = () => { setPage(1); setRevision((value) => value + 1); };
  const pages = list ? Math.ceil(list.total / PER_PAGE) : 0;

  return (
    <section className="card" aria-labelledby="location-catches-title">
      <h2 id="location-catches-title">Ulovi</h2>
      <h3>Rekordni ulov</h3>
      {recordState === "loading" && <p>Ucitavanje rekorda...</p>}
      {recordState === "error" && <p role="alert">Rekord trenutno nije dostupan. <button type="button" onClick={refresh}>Pokusaj ponovo</button></p>}
      {recordState === "ready" && (record ? <CatchDetails item={record} /> : <p>Jos nema zabelezenih ulova.</p>)}
      <h3>Lista ulova</h3>
      {listState === "loading" && <p>Ucitavanje ulova...</p>}
      {listState === "error" && <p role="alert">Lista trenutno nije dostupna. <button type="button" onClick={refresh}>Pokusaj ponovo</button></p>}
      {listState === "ready" && list && (
        <>
          {list.items.length === 0 ? <p>Na ovoj strani nema ulova.</p> : (
            <div className="location-grid">{list.items.map((item) => <CatchDetails key={item.id} item={item} />)}</div>
          )}
          {pages > 1 && (
            <nav className="pagination" aria-label="Strane ulova">
              <button type="button" disabled={page <= 1} onClick={() => setPage(page - 1)}>Prethodna</button>
              <span>Strana {page} od {pages}</span>
              <button type="button" disabled={page >= pages} onClick={() => setPage(page + 1)}>Sledeca</button>
            </nav>
          )}
        </>
      )}
      {(role === ROLES.RIBOLOVAC || role === ROLES.AUTOR) && (
        <>
          <h3>Zabelezi ulov na ovoj lokaciji</h3>
          <CatchEntryForm locationId={locationId} onCreated={() => { toast.success("Ulov je zabelezen."); refresh(); }} />
          <p><Link to="/ulovi">Moj dnevnik ulova</Link></p>
        </>
      )}
    </section>
  );
}
