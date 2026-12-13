import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import api from "../src/services/api";
import LocationsPage from "../src/pages/LocationsPage";
import { location } from "./fixtures";

vi.mock("../src/services/api", () => ({ default: { get: vi.fn() } }));
const auth = { role: null };
vi.mock("../src/hooks/useAuth", () => ({ useAuth: () => auth }));

const lastListParams = () => api.get.mock.calls.filter(([url]) => url === "/locations").at(-1)[1].params;

const renderAt = (url) => render(<MemoryRouter initialEntries={[url]}><LocationsPage /></MemoryRouter>);

beforeEach(() => {
  auth.role = null;
  api.get.mockReset();
  api.get.mockImplementation(async (url) =>
    url === "/locations/species"
      ? { data: { items: [{ id: 1, name: "som" }] } }
      : { data: { items: [location], total: 30, pages: 3 } }
  );
});

describe("lista lokacija", () => {
  it("filteri iz adrese idu serveru, nepoznate vrednosti se ignorisu", async () => {
    renderAt("/locations?page=2&q=dunav&water_type=reka&difficulty=xx&species=1&is_free=true");
    expect(await screen.findByText("Dunav kod Zemuna")).toBeTruthy();
    expect(lastListParams()).toEqual({
      page: 2, per_page: 12, q: "dunav", water_type: "reka", species_id: "1", is_free: "true",
    });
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
