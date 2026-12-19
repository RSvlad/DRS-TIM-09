import { useCallback, useEffect, useRef, useState } from "react";
import api from "../../services/api";
import CommentForm from "./CommentForm";
import { assetUrl } from "../../services/config";

const PER_PAGE = 10;

function formatDateTime(iso) {
  return iso ? new Date(iso).toLocaleString("sr-Latn-RS") : "";
}

/** Jedan komentar: naslov, ko i kada, tekst i (opciono) slika ulova. */
function CommentItem({ comment }) {
  return (
    <li className="comment">
      <h3 className="comment-title">{comment.title}</h3>
      <p className="profile-meta">
        {comment.user.first_name} {comment.user.last_name} Â· {formatDateTime(comment.created_at)}
      </p>
      <p className="location-text">{comment.text}</p>
      {comment.image_url && (
        <img className="comment-image" src={assetUrl(comment.image_url)} alt={`Slika ulova uz komentar "${comment.title}"`} />
      )}
    </li>
  );
}

/**
 * Komentari lokacije (#23): lista, najnoviji prvo, po 10, sa dugmetom "Prikazi jos".
 * Komponenta sama dohvata podatke i sama prikazuje ucitavanje i gresku.
 */
export default function LocationComments({ locationId }) {
  const [items, setItems] = useState([]);
  const [page, setPage] = useState(0); // poslednja ucitana strana, 0 = nista nije ucitano
  const [pages, setPages] = useState(0);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const requestId = useRef(0); // odgovor za staru lokaciju ili staru stranu se ignorise

  const loadPage = useCallback(async (nextPage) => {
    const current = ++requestId.current;
    setLoading(true);
    setError(null);
    try {
      const { data } = await api.get(`/locations/${locationId}/comments`, {
        params: { page: nextPage, per_page: PER_PAGE },
      });
      if (current !== requestId.current) return;
      // Dok se lista cita, neko moze da doda komentar pa se strane pomere: duplikati se izbacuju.
      setItems((old) => {
        const known = new Set(old.map((c) => c.id));
        return [...old, ...data.items.filter((c) => !known.has(c.id))];
      });
      setPage(data.page);
      setPages(data.pages);
      setTotal(data.total);
    } catch (err) {
      if (current === requestId.current) setError(err.message);
    } finally {
      if (current === requestId.current) setLoading(false);
    }
  }, [locationId]);

  useEffect(() => {
    setItems([]);
    setPage(0);
    setPages(0);
    setTotal(0);
    loadPage(1);
  }, [loadPage]);

  // Novi komentar ide na vrh liste. Odgovor za lokaciju koju je korisnik u medjuvremenu napustio se ne dodaje.
  const handleCreated = (comment) => {
    if (comment.location_id !== locationId) return;
    setItems((old) => (old.some((c) => c.id === comment.id) ? old : [comment, ...old]));
    setTotal((n) => n + 1);
  };

  return (
    <section className="card" aria-labelledby="comments-title">
      <h2 id="comments-title">Komentari{total > 0 ? ` (${total})` : ""}</h2>
      <CommentForm key={locationId} locationId={locationId} onCreated={handleCreated} />
      {items.length > 0 && (
        <ul className="comment-list">
          {items.map((comment) => <CommentItem key={comment.id} comment={comment} />)}
        </ul>
      )}
      {!loading && !error && items.length === 0 && <p className="field-hint">Jos nema komentara.</p>}
      {loading && <p className="field-hint">Ucitavanje komentara...</p>}
      {error && (
        <p className="form-error" role="alert">
          {error}{" "}
          <button type="button" className="button-secondary button-small" onClick={() => loadPage(page + 1)}>
            Pokusaj ponovo
          </button>
        </p>
      )}
      {!loading && !error && page < pages && (
        <button type="button" className="button-secondary" onClick={() => loadPage(page + 1)}>
          Prikazi jos komentara
        </button>
      )}
    </section>
  );
}
