import { Link } from "react-router-dom";

export default function ForbiddenPage() {
  return (
    <section>
      <h1>Pristup nije dozvoljen</h1>
      <p>Nemate dozvolu da otvorite ovu stranicu.</p>
      <Link to="/">Nazad na pocetnu</Link>
    </section>
  );
}
