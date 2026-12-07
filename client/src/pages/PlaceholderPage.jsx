/** Privremena stranica dok je zadatak u izradi. Zameniti pravom stranicom u App.jsx. */
export default function PlaceholderPage({ title, issue }) {
  return (
    <section>
      <h1>{title}</h1>
      <p>Stranica je u izradi (zadatak #{issue}).</p>
    </section>
  );
}
