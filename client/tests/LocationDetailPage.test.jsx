import { beforeEach, describe, expect, it, vi } from "vitest";
import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useNavigate } from "react-router-dom";
import api from "../src/services/api";
import LocationDetailPage from "../src/pages/LocationDetailPage";
import { location } from "./fixtures";

vi.mock("../src/services/api", () => ({ default: { get: vi.fn(), put: vi.fn(), delete: vi.fn() } }));
const auth = { user: null };
vi.mock("../src/hooks/useAuth", () => ({ useAuth: () => auth }));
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
