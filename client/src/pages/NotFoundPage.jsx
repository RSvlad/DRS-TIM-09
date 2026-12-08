import { Link } from "react-router-dom";

export default function NotFoundPage() {
  return (
    <section>
      <h1>Stranica ne postoji</h1>
      <p>Adresa koju ste uneli nije ispravna.</p>
      <Link to="/">Nazad na pocetnu</Link>
    </section>
  );
}
