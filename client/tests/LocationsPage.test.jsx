import { beforeEach, describe, expect, it, vi } from "vitest";
import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import api from "../src/services/api";
import LocationsPage from "../src/pages/LocationsPage";
import { location } from "./fixtures";

vi.mock("../src/services/api", () => ({ default: { get: vi.fn(), put: vi.fn(), delete: vi.fn() } }));
const auth = { role: null };
vi.mock("../src/hooks/useAuth", () => ({ useAuth: () => auth }));
const toast = { success: vi.fn(), error: vi.fn(), info: vi.fn() };
vi.mock("../src/hooks/useToast", () => ({ useToast: () => toast }));

let favoriteIds = [];

const lastListParams = () => api.get.mock.calls.filter(([url]) => url === "/locations").at(-1)[1].params;

const renderAt = (url) => render(<MemoryRouter initialEntries={[url]}><LocationsPage /></MemoryRouter>);

beforeEach(() => {
  auth.role = null;
  auth.user = undefined;
  api.get.mockReset();
  api.put.mockReset();
  api.delete.mockReset();
  toast.error.mockReset();
  favoriteIds = [];
  api.get.mockImplementation(async (url) => {
    if (url === "/locations/species") return { data: { items: [{ id: 1, name: "som" }] } };
    if (url === "/locations/favorites/ids") return { data: { ids: favoriteIds } };
    return { data: { items: [{ ...location, favorites_count: 2 }], total: 30, pages: 3 } };
  });
});

describe("lista lokacija", () => {
  it("filteri iz adrese idu serveru, nepoznate vrednosti se ignorisu", async () => {
    renderAt("/locations?page=2&q=dunav&water_type=reka&difficulty=xx&species=1&is_free=true");
    expect(await screen.findByText("Dunav kod Zemuna")).toBeTruthy();
    expect(lastListParams()).toEqual({
      page: 2, per_page: 12, q: "dunav", water_type: "reka", species_id: "1", is_free: "true",
    });
  });

  it("q iz adrese sa samim razmacima se ne salje serveru", async () => {
    renderAt("/locations?q=%20%20");
    expect(await screen.findByText("Dunav kod Zemuna")).toBeTruthy();
    expect(lastListParams()).toEqual({ page: 1, per_page: 12 });
  });

  it("ukucan tekst pretrage ide uz promenu filtera", async () => {
    const user = userEvent.setup();
    renderAt("/locations");
    await screen.findByText("Dunav kod Zemuna");
    await user.type(screen.getByLabelText("Naziv"), " dunav ");
    await user.selectOptions(screen.getByLabelText("Tip vode"), "reka");
    expect(lastListParams()).toMatchObject({ page: 1, q: "dunav", water_type: "reka" });
    expect(screen.getByLabelText("Naziv").value).toBe("dunav"); // polje prikazuje ono sto je primenjeno
  });

  it("promena strane ne primenjuje neposlat tekst pretrage", async () => {
    const user = userEvent.setup();
    renderAt("/locations?q=sava");
    await user.type(await screen.findByLabelText("Naziv"), "x");
    await user.click(screen.getByRole("button", { name: "Sledeca" }));
    expect(lastListParams()).toMatchObject({ page: 2, q: "sava" });
  });

  it("promena strane i filtera salje nov zahtev; filter vraca na prvu stranu", async () => {
    const user = userEvent.setup();
    renderAt("/locations");
    await user.click(await screen.findByRole("button", { name: "Sledeca" }));
    expect(lastListParams().page).toBe(2);
    await user.selectOptions(screen.getByLabelText("Tip vode"), "jezero");
    expect(lastListParams()).toMatchObject({ page: 1, water_type: "jezero" });
  });

  it("dugme za novu lokaciju vidi samo autor", async () => {
    renderAt("/locations");
    await screen.findByText("Dunav kod Zemuna");
    expect(screen.queryByText("Nova lokacija")).toBeNull();
    auth.role = "autor";
    renderAt("/locations");
    expect(await screen.findByText("Nova lokacija")).toBeTruthy();
  });
});

describe("omiljene na kartici", () => {
  it("neprijavljen vidi samo broj, bez dugmeta", async () => {
    renderAt("/locations");
    expect(await screen.findByText("Dunav kod Zemuna")).toBeTruthy();
    expect(screen.queryByRole("button", { name: /omiljen/i })).toBeNull();
    expect(screen.getByText("(omiljena kod 2 korisnika)")).toBeTruthy();
    expect(api.get.mock.calls.some(([url]) => url === "/locations/favorites/ids")).toBe(false);
  });

  it("srce je popunjeno za omiljenu lokaciju, a klik je uklanja i osvezava broj", async () => {
    auth.user = { id: 99 };
    favoriteIds = [7];
    api.delete.mockResolvedValue({});
    api.get.mockImplementation(async (url) => {
      if (url === "/locations/species") return { data: { items: [] } };
      if (url === "/locations/favorites/ids") return { data: { ids: [7] } };
      if (url === "/locations/7/favorite") return { data: { is_favorite: false, favorites_count: 1 } };
      return { data: { items: [{ ...location, favorites_count: 2 }], total: 1, pages: 1 } };
    });
    const user = userEvent.setup();
    renderAt("/locations");
    const heart = await screen.findByRole("button", { name: /Ukloni iz omiljenih/ });
    expect(heart.getAttribute("aria-pressed")).toBe("true");

    await user.click(heart);
    expect(api.delete).toHaveBeenCalledWith("/locations/7/favorite");
    const added = await screen.findByRole("button", { name: /Dodaj u omiljene \(omiljena kod 1 korisnika\)/ });
    expect(added.getAttribute("aria-pressed")).toBe("false");
  });

  it("klik na prazno srce dodaje lokaciju i povecava broj", async () => {
    auth.user = { id: 99 };
    api.put.mockResolvedValue({ data: { is_favorite: true, favorites_count: 3 } });
    const user = userEvent.setup();
    renderAt("/locations");
    await user.click(await screen.findByRole("button", { name: /Dodaj u omiljene/ }));
    expect(api.put).toHaveBeenCalledWith("/locations/7/favorite");
    expect(await screen.findByRole("button", { name: /Ukloni iz omiljenih \(omiljena kod 3 korisnika\)/ })).toBeTruthy();
  });

  it("srce je onemoguceno dok se ne ucita koje su omiljene", async () => {
    auth.user = { id: 99 };
    let finish;
    api.get.mockImplementation((url) => {
      if (url === "/locations/species") return Promise.resolve({ data: { items: [] } });
      if (url === "/locations/favorites/ids") return new Promise((resolve) => { finish = resolve; });
      return Promise.resolve({ data: { items: [{ ...location, favorites_count: 2 }], total: 1, pages: 1 } });
    });
    renderAt("/locations");
    const heart = await screen.findByRole("button", { name: /omiljen/ });
    expect(heart.disabled).toBe(true);
    await act(async () => { finish({ data: { ids: [] } }); });
    expect(screen.getByRole("button", { name: /Dodaj u omiljene/ }).disabled).toBe(false);
  });

  it("greska pri dodavanju se javlja porukom, a srce ostaje isto", async () => {
    auth.user = { id: 99 };
    api.put.mockRejectedValue({ status: 500, message: "Greska servera." });
    const user = userEvent.setup();
    renderAt("/locations");
    await user.click(await screen.findByRole("button", { name: /Dodaj u omiljene/ }));
    expect(toast.error).toHaveBeenCalledWith("Greska servera.");
    expect(screen.getByRole("button", { name: /Dodaj u omiljene/ }).getAttribute("aria-pressed")).toBe("false");
  });

  it("ako id-jevi omiljenih ne mogu da se ucitaju, lista radi i javlja se napomena", async () => {
    auth.user = { id: 99 };
    api.get.mockImplementation(async (url) => {
      if (url === "/locations/species") return { data: { items: [] } };
      if (url === "/locations/favorites/ids") throw { status: 500, message: "Nedostupno." };
      return { data: { items: [location], total: 1, pages: 1 } };
    });
    renderAt("/locations");
    expect(await screen.findByText("Dunav kod Zemuna")).toBeTruthy();
    expect(await screen.findByText(/trenutno nisu dostupne: Nedostupno\./)).toBeTruthy();
  });
});

describe("ponovni pokusaj za omiljene na listi", () => {
  it("dugme ponovo ucitava id-jeve omiljenih posle greske", async () => {
    auth.user = { id: 99 };
    let idsCalls = 0;
    api.get.mockImplementation(async (url) => {
      if (url === "/locations/species") return { data: { items: [] } };
      if (url === "/locations/favorites/ids") {
        idsCalls += 1;
        if (idsCalls === 1) throw { status: 500, message: "Nedostupno." };
        return { data: { ids: [7] } };
      }
      return { data: { items: [{ ...location, favorites_count: 2 }], total: 1, pages: 1 } };
    });
    const user = userEvent.setup();
    renderAt("/locations");
    expect(await screen.findByText(/trenutno nisu dostupne: Nedostupno\./)).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Pokusaj ponovo" }));
    expect(await screen.findByRole("button", { name: /Ukloni iz omiljenih/ })).toBeTruthy();
    expect(screen.queryByText(/trenutno nisu dostupne/)).toBeNull();
  });
});