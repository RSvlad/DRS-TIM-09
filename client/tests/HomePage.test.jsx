import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import api from "../src/services/api";
import HomePage from "../src/pages/HomePage";
import { location } from "./fixtures";

vi.mock("../src/services/api", () => ({ default: { get: vi.fn(), put: vi.fn(), delete: vi.fn() } }));
const auth = { user: null };
vi.mock("../src/hooks/useAuth", () => ({ useAuth: () => auth }));
const toast = { success: vi.fn(), error: vi.fn(), info: vi.fn() };
vi.mock("../src/hooks/useToast", () => ({ useToast: () => toast }));

const author = {
  id: 3, first_name: "Ana", last_name: "Anic", image_url: null,
  average_rating: 4.5, rating_count: 2, location_count: 1,
};
const respond = async (url) => ({ data: { items: url.startsWith("/authors") ? [author] : [location] } });
const renderPage = () => render(<MemoryRouter><HomePage /></MemoryRouter>);

beforeEach(() => {
  api.get.mockReset().mockImplementation(respond);
});

describe("pocetna stranica", () => {
  it("prikazuje popularne lokacije i top autore", async () => {
    renderPage();
    expect(await screen.findByRole("link", { name: "Dunav kod Zemuna" })).toBeTruthy();
    expect(screen.getAllByRole("link", { name: "Ana Anic" })[0].getAttribute("href")).toBe("/autori/3");
    expect(api.get).toHaveBeenCalledWith("/locations/popular?by=rating&limit=6");
    expect(api.get).toHaveBeenCalledWith("/authors/top?limit=5");
  });

  it("menja poredak popularnih lokacija", async () => {
    const user = userEvent.setup();
    renderPage();
    await user.click(screen.getByRole("button", { name: "Najcesce omiljene" }));
    expect(api.get).toHaveBeenCalledWith("/locations/popular?by=favorites&limit=6");
  });

  it("prazne liste imaju poruku", async () => {
    api.get.mockResolvedValue({ data: { items: [] } });
    renderPage();
    expect(await screen.findByText("Jos nema ocenjenih lokacija.")).toBeTruthy();
    expect(await screen.findByText("Jos nema ocenjenih autora.")).toBeTruthy();
  });

  it("greska jedne liste ne sklanja drugu i nudi ponovni pokusaj", async () => {
    api.get.mockImplementation(async (url) => {
      if (url.startsWith("/authors")) throw { status: 500, message: "Greska servera." };
      return respond(url);
    });
    const user = userEvent.setup();
    renderPage();
    expect(await screen.findByText("Greska servera.")).toBeTruthy();
    expect(screen.getByRole("link", { name: "Dunav kod Zemuna" })).toBeTruthy();
    api.get.mockImplementation(respond);
    await user.click(screen.getByRole("button", { name: "Pokusaj ponovo" }));
    expect(await screen.findByText("Lokacija: 1", { exact: false })).toBeTruthy();
  });
});
