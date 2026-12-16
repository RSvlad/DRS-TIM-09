import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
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
  api.get.mockReset().mockImplementation((url) =>
    Promise.resolve({ data: url.endsWith("/rating") ? { average_rating: null, rating_count: 0, my_rating: null } : { location } })
  );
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

  it("za nepostojecu lokaciju javlja gresku", async () => {
    api.get.mockRejectedValue({ status: 404, message: "x" });
    renderPage();
    expect(await screen.findByText("Lokacija ne postoji.")).toBeTruthy();
  });
});
