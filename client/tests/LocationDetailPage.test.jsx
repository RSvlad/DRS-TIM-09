import { beforeEach, describe, expect, it, vi } from "vitest";
import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useNavigate } from "react-router-dom";
import api from "../src/services/api";
import LocationDetailPage from "../src/pages/LocationDetailPage";
import { location } from "./fixtures";

vi.mock("../src/services/api", () => ({ default: { get: vi.fn(), put: vi.fn(), delete: vi.fn() } }));
vi.mock("../src/components/catches/LocationCatches", () => ({ default: () => null }));
const auth = { user: null };
vi.mock("../src/hooks/useAuth", () => ({ useAuth: () => auth }));
const emptyComments = { data: { items: [], page: 1, per_page: 10, total: 0, pages: 0 } };
const toast = { success: vi.fn(), error: vi.fn(), info: vi.fn() };
vi.mock("../src/hooks/useToast", () => ({ useToast: () => toast }));

const renderPage = () =>
  render(
    <MemoryRouter initialEntries={["/locations/7"]}>
      <Routes>
        <Route path="/locations/:id" element={<LocationDetailPage />} />
        <Route path="/locations" element={<p>lista</p>} />
      </Routes>
    </MemoryRouter>
  );

beforeEach(() => {
  auth.user = null;
  const responses = {
    "/rating": { average_rating: null, rating_count: 0, my_rating: null },
    "/comments": { items: [], page: 1, per_page: 10, total: 0, pages: 0 },
  };
  api.get.mockReset().mockImplementation((url) => {
    const suffix = Object.keys(responses).find((s) => url.endsWith(s));
    return Promise.resolve({ data: suffix ? responses[suffix] : { location } });
  });
  api.put.mockReset();
  api.delete.mockReset().mockResolvedValue({});
});

describe("stranica lokacije", () => {
  it("prikazuje podatke, a izmenu i brisanje ne nudi drugima", async () => {
    auth.user = { id: 99 };
    renderPage();
    expect(await screen.findByRole("heading", { name: "Dunav kod Zemuna" })).toBeTruthy();
    expect(screen.getByText("Som")).toBeTruthy();
    expect(screen.queryByText("Izmeni")).toBeNull();
    expect(screen.queryByRole("button", { name: "Obrisi" })).toBeNull();
  });

  it("autor brise lokaciju tek posle potvrde", async () => {
    auth.user = { id: 3 };
    const user = userEvent.setup();
    renderPage();
    await user.click(await screen.findByRole("button", { name: "Obrisi" }));
    expect(api.delete).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: "Obrisi lokaciju", hidden: true }));
    expect(api.delete).toHaveBeenCalledWith("/locations/7");
    expect(await screen.findByText("lista")).toBeTruthy();
  });

  it("posle ocene zaglavlje dobija novi prosek", async () => {
    auth.user = { id: 99 };
    api.put.mockResolvedValue({ data: { average_rating: 4, rating_count: 1, my_rating: 4 } });
    const user = userEvent.setup();
    renderPage();
    expect(await screen.findByText("Jos nema ocena")).toBeTruthy();
    await user.click(await screen.findByRole("button", { name: "Oceni 4 od 5" }));
    expect(await screen.findByLabelText("Prosecna ocena 4,0 od 5, 1 ocena")).toBeTruthy();
    expect(screen.queryByText("Jos nema ocena")).toBeNull();
  });

  it("odlazak na drugu lokaciju dok se ocena cuva ne ruzi stranicu i ne meni prosek nove lokacije", async () => {
    auth.user = { id: 99 };
    const other = { ...location, id: 8, name: "Savsko jezero" };
    api.get.mockImplementation((url) => {
      if (url.endsWith("/rating")) return Promise.resolve({ data: { average_rating: null, rating_count: 0, my_rating: null } });
      if (url.endsWith("/comments")) return Promise.resolve({ data: { items: [], page: 1, per_page: 10, total: 0, pages: 0 } });
      return Promise.resolve({ data: { location: url === "/locations/8" ? other : location } });
    });
    let finishPut;
    api.put.mockReturnValue(new Promise((resolve) => { finishPut = resolve; }));
    function GoTo() {
      const navigate = useNavigate();
      return <button type="button" onClick={() => navigate("/locations/8")}>Na drugu lokaciju</button>;
    }
    const user = userEvent.setup();
    render(
      <MemoryRouter initialEntries={["/locations/7"]}>
        <GoTo />
        <Routes>
          <Route path="/locations/:id" element={<LocationDetailPage />} />
        </Routes>
      </MemoryRouter>
    );
    await user.click(await screen.findByRole("button", { name: "Oceni 4 od 5" }));
    await user.click(screen.getByRole("button", { name: "Na drugu lokaciju" }));
    expect(await screen.findByRole("heading", { name: "Savsko jezero" })).toBeTruthy();

    await act(async () => { finishPut({ data: { average_rating: 4, rating_count: 1, my_rating: 4 } }); });
    expect(screen.getByRole("heading", { name: "Savsko jezero" })).toBeTruthy(); // stranica je cela
    expect(screen.getByText("Jos nema ocena")).toBeTruthy(); // prosek stare lokacije nije prebacen na novu
  });

  it("za nepostojecu lokaciju javlja gresku", async () => {
    api.get.mockRejectedValue({ status: 404, message: "x" });
    renderPage();
    expect(await screen.findByText("Lokacija ne postoji.")).toBeTruthy();
  });
});

describe("omiljene na stranici lokacije", () => {
  const withFavorite = (favorite) =>
    api.get.mockImplementation((url) => {
      if (url.endsWith("/rating")) return Promise.resolve({ data: { average_rating: null, rating_count: 0, my_rating: null } });
      if (url.endsWith("/comments")) return Promise.resolve(emptyComments);
      if (url === "/locations/7/favorite") return Promise.resolve({ data: favorite });
      return Promise.resolve({ data: { location: { ...location, favorites_count: 1 } } });
    });

  it("neprijavljen vidi broj, a stanje omiljene se ne trazi", async () => {
    withFavorite({ is_favorite: false, favorites_count: 1 });
    renderPage();
    expect(await screen.findByRole("heading", { name: "Dunav kod Zemuna" })).toBeTruthy();
    expect(screen.getByText("(omiljena kod 1 korisnika)")).toBeTruthy();
    expect(screen.queryByRole("button", { name: /omiljen/i })).toBeNull();
    expect(api.get.mock.calls.some(([url]) => url.endsWith("/favorite"))).toBe(false);
  });

  it("prijavljen vidi svoje stanje i svez broj, a klik uklanja lokaciju iz omiljenih", async () => {
    auth.user = { id: 99 };
    withFavorite({ is_favorite: true, favorites_count: 5 });
    api.delete.mockResolvedValue({});
    const user = userEvent.setup();
    renderPage();
    const heart = await screen.findByRole("button", { name: "Ukloni iz omiljenih (omiljena kod 5 korisnika)" });
    expect(heart.getAttribute("aria-pressed")).toBe("true");

    withFavorite({ is_favorite: false, favorites_count: 4 });
    await user.click(heart);
    expect(api.delete).toHaveBeenCalledWith("/locations/7/favorite");
    expect(await screen.findByRole("button", { name: "Dodaj u omiljene (omiljena kod 4 korisnika)" })).toBeTruthy();
  });

  it("klik dodaje lokaciju u omiljene", async () => {
    auth.user = { id: 99 };
    withFavorite({ is_favorite: false, favorites_count: 1 });
    api.put.mockResolvedValue({ data: { is_favorite: true, favorites_count: 2 } });
    const user = userEvent.setup();
    renderPage();
    await user.click(await screen.findByRole("button", { name: /Dodaj u omiljene/ }));
    expect(api.put).toHaveBeenCalledWith("/locations/7/favorite");
    expect(await screen.findByRole("button", { name: "Ukloni iz omiljenih (omiljena kod 2 korisnika)" })).toBeTruthy();
  });

  it("autor moze da doda i sopstvenu lokaciju", async () => {
    auth.user = { id: 3 };
    withFavorite({ is_favorite: false, favorites_count: 1 });
    renderPage();
    const heart = await screen.findByRole("button", { name: /Dodaj u omiljene/ });
    expect(heart.disabled).toBe(false);
  });

  it("srce je onemoguceno dok stanje ne stigne, a ako ne stigne ostatak stranice radi", async () => {
    auth.user = { id: 99 };
    api.get.mockImplementation((url) => {
      if (url.endsWith("/rating")) return Promise.resolve({ data: { average_rating: null, rating_count: 0, my_rating: null } });
      if (url.endsWith("/comments")) return Promise.resolve(emptyComments);
      if (url === "/locations/7/favorite") return Promise.reject({ status: 500, message: "x" });
      return Promise.resolve({ data: { location } });
    });
    renderPage();
    const heart = await screen.findByRole("button", { name: /omiljen/ });
    expect(heart.disabled).toBe(true);
    expect(screen.getByRole("heading", { name: "Dunav kod Zemuna" })).toBeTruthy();
  });

  it("odlazak na drugu lokaciju dok se omiljena cuva ne dira novu lokaciju", async () => {
    auth.user = { id: 99 };
    const other = { ...location, id: 8, name: "Savsko jezero", favorites_count: 0 };
    api.get.mockImplementation((url) => {
      if (url.endsWith("/rating")) return Promise.resolve({ data: { average_rating: null, rating_count: 0, my_rating: null } });
      if (url.endsWith("/comments")) return Promise.resolve(emptyComments);
      if (url.endsWith("/favorite")) return Promise.resolve({ data: { is_favorite: false, favorites_count: url.includes("/8/") ? 0 : 1 } });
      return Promise.resolve({ data: { location: url === "/locations/8" ? other : { ...location, favorites_count: 1 } } });
    });
    let finishPut;
    api.put.mockReturnValue(new Promise((resolve) => { finishPut = resolve; }));
    function GoTo() {
      const navigate = useNavigate();
      return <button type="button" onClick={() => navigate("/locations/8")}>Na drugu lokaciju</button>;
    }
    const user = userEvent.setup();
    render(
      <MemoryRouter initialEntries={["/locations/7"]}>
        <GoTo />
        <Routes>
          <Route path="/locations/:id" element={<LocationDetailPage />} />
        </Routes>
      </MemoryRouter>
    );
    await user.click(await screen.findByRole("button", { name: /Dodaj u omiljene/ }));
    await user.click(screen.getByRole("button", { name: "Na drugu lokaciju" }));
    expect(await screen.findByRole("heading", { name: "Savsko jezero" })).toBeTruthy();

    await act(async () => { finishPut({ data: { is_favorite: true, favorites_count: 2 } }); });
    // nova lokacija ostaje sa svojim stanjem: nije omiljena, 0 korisnika
    expect(await screen.findByRole("button", { name: "Dodaj u omiljene (omiljena kod 0 korisnika)" })).toBeTruthy();
  });
});

describe("ponovni pokusaj za omiljene", () => {
  const rating = { data: { average_rating: null, rating_count: 0, my_rating: null } };
  const liked = { data: { is_favorite: true, favorites_count: 3 } };

  it("kad padne samo provera omiljene, nudi ponovni pokusaj i srce se omoguci", async () => {
    auth.user = { id: 99 };
    let favoriteCalls = 0;
    api.get.mockImplementation((url) => {
      if (url.endsWith("/rating")) return Promise.resolve(rating);
      if (url.endsWith("/comments")) return Promise.resolve(emptyComments);
      if (url === "/locations/7/favorite") {
        favoriteCalls += 1;
        return favoriteCalls === 1 ? Promise.reject({ status: 500, message: "x" }) : Promise.resolve(liked);
      }
      return Promise.resolve({ data: { location } });
    });
    const user = userEvent.setup();
    renderPage();
    const hint = await screen.findByText(/Omiljene trenutno nisu dostupne/);
    expect(screen.getByRole("button", { name: /omiljen/i }).disabled).toBe(true);

    await user.click(within(hint).getByRole("button", { name: "Pokusaj ponovo" }));
    expect(await screen.findByRole("button", { name: "Ukloni iz omiljenih (omiljena kod 3 korisnika)" })).toBeTruthy();
    expect(screen.queryByText(/Omiljene trenutno nisu dostupne/)).toBeNull();
  });

  it("Pokusaj ponovo posle greske ucitavanja lokacije ucitava i stanje omiljene", async () => {
    auth.user = { id: 99 };
    let locationCalls = 0;
    let favoriteCalls = 0;
    api.get.mockImplementation((url) => {
      if (url.endsWith("/rating")) return Promise.resolve(rating);
      if (url.endsWith("/comments")) return Promise.resolve(emptyComments);
      if (url === "/locations/7/favorite") {
        favoriteCalls += 1;
        return favoriteCalls === 1 ? Promise.reject({ status: 500, message: "x" }) : Promise.resolve(liked);
      }
      if (url === "/locations/7") {
        locationCalls += 1;
        return locationCalls === 1
          ? Promise.reject({ status: 503, message: "Mreza nije dostupna." })
          : Promise.resolve({ data: { location } });
      }
      return Promise.resolve({ data: { location } });
    });
    const user = userEvent.setup();
    renderPage();
    expect(await screen.findByText("Mreza nije dostupna.")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Pokusaj ponovo" }));
    expect(await screen.findByRole("button", { name: "Ukloni iz omiljenih (omiljena kod 3 korisnika)" })).toBeTruthy();
  });
});
