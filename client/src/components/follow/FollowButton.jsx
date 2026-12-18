import { useEffect, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import api from "../../services/api";
import { useAuth } from "../../hooks/useAuth";
import { useToast } from "../../hooks/useToast";

export default function FollowButton({ locationId }) {
  const { user } = useAuth();
  const currentLocation = useLocation();
  const toast = useToast();
  const [following, setFollowing] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const isSignedIn = Boolean(user);

  useEffect(() => {
    let active = true;
    setFollowing(null);
    setError(null);
    setBusy(false);
    if (isSignedIn) {
      api.get(`/locations/${locationId}/follow`).then(({ data }) => {
        if (active) setFollowing(data.following);
      }).catch((err) => {
        if (active && err.status !== 401) setError(err.message);
      });
    }
    return () => { active = false; };
  }, [locationId, user, isSignedIn, attempt]);

  async function toggleFollow() {
    setBusy(true);
    try {
      const url = `/locations/${locationId}/follow`;
      const { data } = following ? await api.delete(url) : await api.post(url);
      setFollowing(data.following);
      toast.success(data.following ? "Lokacija se sada prati." : "Lokacija se vise ne prati.");
    } catch (err) {
      if (err.status !== 401) toast.error(err.message);
    } finally {
      setBusy(false);
    }
  }

  if (!isSignedIn) return (
    <Link className="button-link" to="/login" state={{ from: currentLocation }}>
      Prijavi se za pracenje
    </Link>
  );
  if (error) return (
    <span role="alert">
      {error}{" "}
      <button type="button" onClick={() => setAttempt((value) => value + 1)}>Pokusaj ponovo</button>
    </span>
  );
  return (
    <button type="button" disabled={following === null || busy} onClick={toggleFollow}>
      {following === null ? "Ucitavanje..." : following ? "Otprati" : "Prati"}
    </button>
  );
}
