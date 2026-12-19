import { beforeEach, describe, expect, it, vi } from "vitest";
import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useNavigate } from "react-router-dom";
import api from "../src/services/api";
import FavoritesPage from "../src/pages/FavoritesPage";
import { location } from "./fixtures";

vi.mock("../src/services/api", () => ({ default: { get: vi.fn(), put: vi.fn(), delete: vi.fn() } }));
const auth = { user: { id: 99 } };
vi.mock("../src/hooks/useAuth", () => ({ useAuth: () => auth }));
const toast = { success: vi.fn(), error: vi.fn(), info: vi.fn() };
vi.mock("../src/hooks/useToast", () => ({ useToast: () => toast }));

const second = { ...location, id: 8, name: "Savsko jezero", favorites_count: 1 };
const first = { ...location, favorites_count: 2 };

const lastListParams = () => api.get.mock.calls.filter(([url]) => url === "/locations/favorites").at(-1)[1].params;
const renderAt = (url = "/omiljene") =>
  render(
    <MemoryRouter initialEntries={[url]}>
      <Routes>
        <Route path="/omiljene" element={<FavoritesPage />} />
        <Route path="/locations" element={<p>lista</p>} />
      </Routes>
    </MemoryRouter>
  );

beforeEach(() => {
  api.get.mockReset().mockResolvedValue({ data: { items: [first, second], total: 2, pages: 1 } });
  api.put.mockReset();
  api.delete.mockReset().mockResolvedValue({});
});

describe("stranica omiljenih lokacija", () => {
  it("prikazuje moje omiljene sa popunjenim srcem i ukupnim brojem", async () => {
    renderAt();
    expect(await screen.findByText("Dunav kod Zemuna")).toBeTruthy();
    expect(screen.getByText("Savsko jezero")).toBeTruthy();
    expect(screen.getByText("Ukupno omiljenih: 2")).toBeTruthy();
    expect(screen.getAllByRole("button", { name: /Ukloni iz omiljenih/ })).toHaveLength(2);
    expect(lastListParams()).toEqual({ page: 1, per_page: 12 });
  });

  it("bez omiljenih nudi vezu ka lokacijama", async () => {
    api.get.mockResolvedValue({ data: { items: [], total: 0, pages: 0 } });
    renderAt();
    expect(await screen.findByText(/Nemate omiljenih lokacija/)).toBeTruthy();
    expect(screen.getByRole("link", { name: "Pregledajte lokacije" }).getAttribute("href")).toBe("/locations");
  });

  it("uklanjanje omiljene osvezava listu, pa kartica nestaje", async () => {
    const user = userEvent.setup();
    renderAt();
    await screen.findByText("Savsko jezero");

    api.get.mockImplementation(async (url) =>
      url === "/locations/7/favorite"
        ? { data: { is_favorite: false, favorites_count: 1 } }
        : { data: { items: [second], total: 1, pages: 1 } });
    await user.click(screen.getAllByRole("button", { name: /Ukloni iz omiljenih/ })[0]);

    expect(api.delete).toHaveBeenCalledWith("/locations/7/favorite");
    expect(await screen.findByText("Ukupno omiljenih: 1")).toBeTruthy();
    expect(screen.queryByText("Dunav kod Zemuna")).toBeNull();
  });

  it("strana iz adrese ide serveru, a promena strane trazi novu", async () => {
    api.get.mockResolvedValue({ data: { items: [first], total: 13, pages: 2 } });
    const user = userEvent.setup();
    renderAt("/omiljene?page=2");
    expect(await screen.findByText("Strana 2 od 2")).toBeTruthy();
    expect(lastListParams().page).toBe(2);
    await user.click(screen.getByRole("button", { name: "Prethodna" }));
    expect(lastListParams().page).toBe(1);
  });

  it("prazna strana posle uklanjanja vodi na poslednju postojecu", async () => {
    api.get.mockImplementation(async (_url, { params }) =>
      params.page === 3
        ? { data: { items: [], total: 13, pages: 2 } }
        : { data: { items: [first], total: 13, pages: 2 } });
    renderAt("/omiljene?page=3");
    expect(await screen.findByText("Strana 2 od 2")).toBeTruthy();
    expect(lastListParams().page).toBe(2);
  });

  it("greska pri ucitavanju nudi ponovni pokusaj", async () => {
    api.get.mockRejectedValueOnce({ status: 500, message: "Greska servera." });
    const user = userEvent.setup();
    renderAt();
    expect(await screen.findByText("Greska servera.")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Pokusaj ponovo" }));
    expect(await screen.findByText("Dunav kod Zemuna")).toBeTruthy();
  });
});

describe("uklanjanje dok traje, pa promena strane ili odlazak", () => {
  const deferred = () => {
    let resolve;
    const promise = new Promise((r) => { resolve = r; });
    return { promise, resolve };
  };
  const listCalls = () => api.get.mock.calls.filter(([url]) => url === "/locations/favorites").length;
  const settle = (fn) => act(async () => { fn(); await new Promise((r) => setTimeout(r, 20)); });

  it("osvezava stranu na kojoj je korisnik, a ne onu sa koje je kliknuo", async () => {
    const pending = deferred();
    api.delete.mockReturnValue(pending.promise);
    api.get.mockImplementation(async (url, config) => {
      if (url === "/locations/7/favorite") return { data: { is_favorite: false, favorites_count: 1 } };
      return config.params.page === 1
        ? { data: { items: [first], total: 13, pages: 2 } }
        : { data: { items: [second], total: 13, pages: 2 } };
    });
    const user = userEvent.setup();
    renderAt();
    await user.click(await screen.findByRole("button", { name: /Ukloni iz omiljenih/ }));
    await user.click(screen.getByRole("button", { name: "Sledeca" }));
    expect(await screen.findByText("Savsko jezero")).toBeTruthy();

    await settle(() => pending.resolve({}));
    expect(screen.getByText("Strana 2 od 2")).toBeTruthy();
    expect(screen.getByText("Savsko jezero")).toBeTruthy();
    expect(screen.queryByText("Dunav kod Zemuna")).toBeNull();
    expect(lastListParams().page).toBe(2);
  });

  it("zakasneli odgovor posle odlaska sa stranice ne vraca korisnika na omiljene", async () => {
    const pending = deferred();
    api.delete.mockReturnValue(pending.promise);
    let removed = false;
    api.get.mockImplementation(async (url) => {
      if (url === "/locations/7/favorite") {
        removed = true;
        return { data: { is_favorite: false, favorites_count: 1 } };
      }
      return removed
        ? { data: { items: [], total: 12, pages: 1 } }
        : { data: { items: [first], total: 13, pages: 2 } };
    });
    function GoTo() {
      const navigate = useNavigate();
      return <button type="button" onClick={() => navigate("/locations")}>Na lokacije</button>;
    }
    const user = userEvent.setup();
    render(
      <MemoryRouter initialEntries={["/omiljene?page=2"]}>
        <GoTo />
        <Routes>
          <Route path="/omiljene" element={<FavoritesPage />} />
          <Route path="/locations" element={<p>lista</p>} />
        </Routes>
      </MemoryRouter>
    );
    await user.click(await screen.findByRole("button", { name: /Ukloni iz omiljenih/ }));
    await user.click(screen.getByRole("button", { name: "Na lokacije" }));
    expect(screen.getByText("lista")).toBeTruthy();
    const before = listCalls();

    await settle(() => pending.resolve({}));
    expect(screen.getByText("lista")).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "Omiljene lokacije" })).toBeNull();
    expect(listCalls()).toBe(before);
  });
});