import { beforeEach, describe, expect, it, vi } from "vitest";
import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Link, MemoryRouter, Route, Routes } from "react-router-dom";
import api from "../src/services/api";
import AuthorProfilePage from "../src/pages/AuthorProfilePage";
import LocationCard from "../src/components/locations/LocationCard";
import { location } from "./fixtures";

vi.mock("../src/services/api", () => ({ default: { get: vi.fn(), put: vi.fn(), delete: vi.fn() } }));
const auth = { user: null };
vi.mock("../src/hooks/useAuth", () => ({ useAuth: () => auth }));
const toast = { success: vi.fn(), error: vi.fn(), info: vi.fn() };
vi.mock("../src/hooks/useToast", () => ({ useToast: () => toast }));

const author = {
  id: 3, first_name: "Ana", last_name: "Anic", image_url: null, joined_at: "2026-03-05T10:00:00",
  location_count: 2, average_rating: 4.3, rating_count: 4,
  biggest_catch: {
    id: 1, weight_kg: 7.25, length_cm: 72.5, caught_at: "2026-06-01",
    species: { id: 4, name: "stuka" }, location: { id: 7, name: "Dunav kod Zemuna" },
  },
};
const second = { ...location, id: 8, name: "Savsko jezero" };
const emptyAuthor = { ...author, location_count: 0, average_rating: null, rating_count: 0, biggest_catch: null };

const profileCalls = () => api.get.mock.calls.filter(([url]) => url.startsWith("/authors/"));
const listParams = () => api.get.mock.calls.filter(([url]) => url === "/locations").at(-1)[1].params;

function mockApi({ profile = { data: { author } }, list = { data: { items: [location, second], total: 2, pages: 1 } } } = {}) {
  api.get.mockImplementation(async (url) => {
    if (url.startsWith("/authors/")) return profile;
    if (url === "/locations") return list;
    if (url === "/locations/favorites/ids") return { data: { ids: [7] } };
    throw new Error(`neocekivan poziv ${url}`);
  });
}

const renderAt = (url = "/autori/3") =>
  render(
    <MemoryRouter initialEntries={[url]}>
      <Routes>
        <Route path="/autori/:id" element={<AuthorProfilePage />} />
        <Route path="/locations" element={<p>lista</p>} />
      </Routes>
    </MemoryRouter>
  );

beforeEach(() => {
  auth.user = null;
  api.get.mockReset();
  mockApi();
});

describe("profil autora", () => {
  it("prikazuje podatke, prosek, najveci ulov i lokacije autora", async () => {
    renderAt();
    expect(await screen.findByRole("heading", { name: "Ana Anic" })).toBeTruthy();
    expect(screen.getByText(/Na platformi od/)).toBeTruthy();
    expect(screen.getByLabelText(/Prosecna ocena 4,3 od 5, 4 ocene/)).toBeTruthy();
    expect(screen.getByText("7,25 kg")).toBeTruthy();
    expect(screen.getByText(/Stuka, 72,5 cm/)).toBeTruthy();
    const catchLink = screen.getAllByRole("link", { name: "Dunav kod Zemuna" });
    expect(catchLink.some((a) => a.getAttribute("href") === "/locations/7")).toBe(true);
    expect(await screen.findByText("Savsko jezero")).toBeTruthy();
    expect(screen.getByText("Ukupno lokacija: 2")).toBeTruthy();
    expect(profileCalls()).toEqual([["/authors/3"]]);
    expect(listParams()).toEqual({ author_id: "3", page: 1, per_page: 12 });
  });

  it("bez slike prikazuje inicijale, a sa slikom sliku", async () => {
    mockApi({ profile: { data: { author: { ...author, image_url: "/uploads/5" } } } });
    renderAt();
    const img = await screen.findByRole("img", { name: "Slika autora Ana Anic" });
    expect(img.getAttribute("src")).toContain("/uploads/5");
  });

  it("autor bez ocena, ulova i lokacija ima prazna stanja", async () => {
    mockApi({
      profile: { data: { author: emptyAuthor } },
      list: { data: { items: [], total: 0, pages: 0 } },
    });
    renderAt();
    expect(await screen.findByText("Jos nema zabelezenih ulova")).toBeTruthy();
    expect(screen.getByText("Jos nema ocena")).toBeTruthy();
    expect(await screen.findByText("Autor jos nema objavljenih lokacija.")).toBeTruthy();
  });

  it("nepostojeci autor prikazuje poruku i vezu ka lokacijama", async () => {
    mockApi({ profile: undefined });
    api.get.mockImplementation(async (url) => {
      if (url.startsWith("/authors/")) throw { status: 404, message: "Autor ne postoji." };
      return { data: { items: [], total: 0, pages: 0 } };
    });
    renderAt("/autori/999");
    expect(await screen.findByRole("heading", { name: "Autor ne postoji" })).toBeTruthy();
    expect(screen.getByRole("link", { name: "Pregledajte lokacije" }).getAttribute("href")).toBe("/locations");
  });

  it("greska pri ucitavanju profila nudi ponovni pokusaj", async () => {
    let first = true;
    api.get.mockImplementation(async (url) => {
      if (url.startsWith("/authors/")) {
        if (first) { first = false; throw { status: 500, message: "Greska servera." }; }
        return { data: { author } };
      }
      return { data: { items: [location], total: 1, pages: 1 } };
    });
    const user = userEvent.setup();
    renderAt();
    expect(await screen.findByText("Greska servera.")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Pokusaj ponovo" }));
    expect(await screen.findByRole("heading", { name: "Ana Anic" })).toBeTruthy();
  });

  it("greska liste ne skriva profil i nudi ponovni pokusaj", async () => {
    let failing = true;
    api.get.mockImplementation(async (url) => {
      if (url.startsWith("/authors/")) return { data: { author } };
      if (failing) throw { status: 500, message: "Lista nije dostupna." };
      return { data: { items: [location], total: 1, pages: 1 } };
    });
    const user = userEvent.setup();
    renderAt();
    expect(await screen.findByText("Lista nije dostupna.")).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Ana Anic" })).toBeTruthy();
    failing = false;
    await user.click(screen.getByRole("button", { name: "Pokusaj ponovo" }));
    expect(await screen.findByText("Ukupno lokacija: 1")).toBeTruthy();
    expect(screen.queryByText("Lista nije dostupna.")).toBeNull();
  });
});

describe("lokacije autora: strane", () => {
  it("strana iz adrese ide serveru, a promena strane trazi novu", async () => {
    mockApi({ list: { data: { items: [location], total: 13, pages: 2 } } });
    const user = userEvent.setup();
    renderAt("/autori/3?page=2");
    expect(await screen.findByText("Strana 2 od 2")).toBeTruthy();
    expect(listParams().page).toBe(2);
    await user.click(screen.getByRole("button", { name: "Prethodna" }));
    expect(listParams().page).toBe(1);
  });

  it("prazna strana vodi na poslednju postojecu", async () => {
    api.get.mockImplementation(async (url, config) => {
      if (url.startsWith("/authors/")) return { data: { author } };
      return config.params.page === 5
        ? { data: { items: [], total: 13, pages: 2 } }
        : { data: { items: [location], total: 13, pages: 2 } };
    });
    renderAt("/autori/3?page=5");
    expect(await screen.findByText("Strana 2 od 2")).toBeTruthy();
    expect(listParams().page).toBe(2);
  });
});

describe("prijavljen korisnik", () => {
  it("kartice znaju koje su omiljene", async () => {
    auth.user = { id: 99 };
    renderAt();
    await screen.findByText("Savsko jezero");
    expect(await screen.findAllByRole("button", { name: /omiljen/ })).toHaveLength(2);
    expect(screen.getAllByRole("button", { name: /Ukloni iz omiljenih/ })).toHaveLength(1);
    expect(api.get).toHaveBeenCalledWith("/locations/favorites/ids");
  });
});

describe("prelaz sa autora na autora", () => {
  const deferred = () => {
    let resolve;
    const promise = new Promise((r) => { resolve = r; });
    return { promise, resolve };
  };

  it("zakasneli odgovor prethodnog autora ne prepisuje novog", async () => {
    const slow = deferred();
    const other = { ...author, id: 4, first_name: "Bora", last_name: "Boric" };
    api.get.mockImplementation(async (url) => {
      if (url === "/authors/3") return slow.promise;
      if (url === "/authors/4") return { data: { author: other } };
      return { data: { items: [], total: 0, pages: 0 } };
    });
    const user = userEvent.setup();
    render(
      <MemoryRouter initialEntries={["/autori/3"]}>
        <Link to="/autori/4">Drugi autor</Link>
        <Routes>
          <Route path="/autori/:id" element={<AuthorProfilePage />} />
        </Routes>
      </MemoryRouter>
    );
    await user.click(screen.getByRole("link", { name: "Drugi autor" }));
    expect(await screen.findByRole("heading", { name: "Bora Boric" })).toBeTruthy();

    await act(async () => {
      slow.resolve({ data: { author } });
      await new Promise((r) => setTimeout(r, 20));
    });
    expect(screen.getByRole("heading", { name: "Bora Boric" })).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "Ana Anic" })).toBeNull();
  });
});

describe("veza ka profilu", () => {
  it("ime autora na kartici lokacije vodi na njegov profil", () => {
    render(
      <MemoryRouter>
        <LocationCard location={location} />
      </MemoryRouter>
    );
    expect(screen.getByRole("link", { name: "Ana Anic" }).getAttribute("href")).toBe("/autori/3");
  });
});
