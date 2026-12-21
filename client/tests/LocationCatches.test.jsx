import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import LocationCatches from "../src/components/catches/LocationCatches";
import api from "../src/services/api";

const mocks = vi.hoisted(() => ({ role: null, success: vi.fn() }));
vi.mock("../src/services/api", () => ({ default: { get: vi.fn(), post: vi.fn() } }));
vi.mock("../src/hooks/useAuth", () => ({ useAuth: () => ({ role: mocks.role }) }));
vi.mock("../src/hooks/useToast", () => ({ useToast: () => ({ success: mocks.success }) }));
vi.mock("../src/hooks/useSpecies", () => ({
  useSpecies: () => ({ species: [{ id: 2, name: "som" }], error: null }),
}));

const item = {
  id: 1, species: { id: 2, name: "som" }, user: { first_name: "Petar", last_name: "Petrovic" },
  weight_kg: 8, length_cm: 70, caught_on: "2025-06-01", image_url: null,
};
const show = () => render(<MemoryRouter><LocationCatches locationId={7} /></MemoryRouter>);

beforeEach(() => {
  vi.clearAllMocks();
  mocks.role = null;
  api.get.mockImplementation((url) => Promise.resolve({
    data: url.endsWith("/record") ? { record: item } : { items: [item], total: 11 },
  }));
});

describe("ulovi lokacije", () => {
  it("prikazuje rekord i listu sa paginacijom", async () => {
    const user = userEvent.setup();
    show();
    expect(await screen.findAllByText("Zabelezio: Petar Petrovic")).toHaveLength(2);
    await user.click(screen.getByRole("button", { name: "Sledeca" }));
    await waitFor(() => expect(api.get).toHaveBeenCalledWith("/locations/7/catches", {
      params: { page: 2, per_page: 10 },
    }));
    expect(screen.queryByRole("button", { name: "Zabelezi ulov" })).toBeNull();
  });

  it("prikazuje prazno stanje i omogucava ponovni pokusaj", async () => {
    const user = userEvent.setup();
    api.get.mockRejectedValueOnce(new Error("greska"))
      .mockResolvedValueOnce({ data: { items: [], total: 0 } });
    show();
    expect(await screen.findByText(/Rekord trenutno nije dostupan/)).toBeTruthy();
    api.get.mockResolvedValue({ data: { record: null, items: [], total: 0 } });
    await user.click(screen.getByRole("button", { name: "Pokusaj ponovo" }));
    expect(await screen.findByText("Jos nema zabelezenih ulova.")).toBeTruthy();
    expect(await screen.findByText("Na ovoj strani nema ulova.")).toBeTruthy();
  });

  it("prijavljen ribolovac belezi ulov na otvorenoj lokaciji", async () => {
    mocks.role = "ribolovac";
    api.post.mockResolvedValue({ data: {} });
    const user = userEvent.setup();
    show();
    await user.click(await screen.findByRole("button", { name: "Zabelezi ulov" }));
    expect(screen.getByText("Izaberite vrstu ribe.")).toBeTruthy();
    await user.selectOptions(screen.getByLabelText("Vrsta ribe"), "2");
    await user.type(screen.getByLabelText("Tezina (kg)"), "8");
    await user.type(screen.getByLabelText("Duzina (cm)"), "70");
    await user.click(screen.getByRole("button", { name: "Zabelezi ulov" }));
    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/catches", expect.objectContaining({
      location_id: 7, species_id: 2, weight_kg: 8, length_cm: 70,
    })));
    expect(mocks.success).toHaveBeenCalled();
  });
});
