import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import api from "../src/services/api";
import LocationFormPage from "../src/pages/LocationFormPage";
import { location } from "./fixtures";

vi.mock("../src/services/api", () => ({ default: { get: vi.fn(), post: vi.fn(), put: vi.fn() } }));
const auth = { user: { id: 3 } };
vi.mock("../src/hooks/useAuth", () => ({ useAuth: () => auth }));
const toast = { success: vi.fn(), error: vi.fn(), info: vi.fn() };
vi.mock("../src/hooks/useToast", () => ({ useToast: () => toast }));

const renderAt = (url) =>
  render(
    <MemoryRouter initialEntries={[url]}>
      <Routes>
        <Route path="/locations/new" element={<LocationFormPage />} />
        <Route path="/locations/:id/edit" element={<LocationFormPage />} />
        <Route path="/locations/:id" element={<p>detalj</p>} />
      </Routes>
    </MemoryRouter>
  );

beforeEach(() => {
  toast.error.mockClear();
  api.get.mockReset().mockImplementation(async (url) =>
    url === "/locations/species" ? { data: { items: [{ id: 1, name: "som" }] } } : { data: { location } }
  );
  api.post.mockReset();
  api.put.mockReset().mockResolvedValue({ data: { location } });
});

describe("forma lokacije", () => {
  it("prazna forma se ne salje", async () => {
    const user = userEvent.setup();
    renderAt("/locations/new");
    await user.click(screen.getByRole("button", { name: "Napravi lokaciju" }));
    expect(screen.getByText("Ispravite oznacena polja.")).toBeTruthy();
    expect(api.post).not.toHaveBeenCalled();
  });

  it("izmena salje brojeve, a ne tekst", async () => {
    const user = userEvent.setup();
    renderAt("/locations/7/edit");
    const latitude = await screen.findByLabelText("Geografska sirina");
    await user.clear(latitude);
    await user.type(latitude, "45,5");
    await user.click(screen.getByRole("button", { name: "Sacuvaj izmene" }));
    expect(api.put).toHaveBeenCalledWith("/locations/7", expect.objectContaining({
      latitude: 45.5, trip_duration_hours: 6, species_ids: [1],
    }));
    expect(await screen.findByText("detalj")).toBeTruthy();
  });

  it("neuspela slika ne ponistava sacuvane podatke", async () => {
    api.put.mockImplementation(async (url) => {
      if (url.endsWith("/image")) throw new Error("prevelika");
      return { data: { location } };
    });
    const user = userEvent.setup();
    renderAt("/locations/7/edit");
    await user.upload(await screen.findByLabelText("Slika"), new File(["x"], "a.png", { type: "image/png" }));
    await user.click(screen.getByRole("button", { name: "Sacuvaj izmene" }));
    expect(await screen.findByText("detalj")).toBeTruthy();
    expect(toast.error).toHaveBeenCalledWith(expect.stringContaining("prevelika"));
  });

  it("tudju lokaciju ne daje da se menja", async () => {
    auth.user = { id: 99 };
    renderAt("/locations/7/edit");
    expect(await screen.findByText("Samo autor lokacije moze da je menja.")).toBeTruthy();
    auth.user = { id: 3 };
  });
});
