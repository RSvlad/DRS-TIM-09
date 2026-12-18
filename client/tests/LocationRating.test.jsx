import { beforeEach, describe, expect, it, vi } from "vitest";
import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import api from "../src/services/api";
import LocationCard from "../src/components/locations/LocationCard";
import LocationRating from "../src/components/locations/LocationRating";
import RatingSummary from "../src/components/locations/RatingSummary";
import { formatRating, ratingCountLabel } from "../src/services/locations";
import { location } from "./fixtures";

vi.mock("../src/services/api", () => ({ default: { get: vi.fn(), put: vi.fn(), delete: vi.fn() } }));
const auth = { user: null };
vi.mock("../src/hooks/useAuth", () => ({ useAuth: () => auth }));
const toast = { success: vi.fn(), error: vi.fn(), info: vi.fn() };
vi.mock("../src/hooks/useToast", () => ({ useToast: () => toast }));

const URL = "/locations/7/rating";
const onSummaryChange = vi.fn();
const noRating = { data: { average_rating: null, rating_count: 0, my_rating: null } };
const myRating = (value) => ({ data: { average_rating: 4, rating_count: 2, my_rating: value } });

const renderRating = () =>
  render(
    <MemoryRouter>
      <LocationRating location={location} onSummaryChange={onSummaryChange} />
    </MemoryRouter>
  );

beforeEach(() => {
  auth.user = null;
  api.get.mockReset().mockResolvedValue(noRating);
  api.put.mockReset();
  api.delete.mockReset().mockResolvedValue({});
  onSummaryChange.mockReset();
  Object.values(toast).forEach((fn) => fn.mockReset());
});

describe("pomocne funkcije za ocene", () => {
  it("prosek ima jednu decimalu sa zarezom", () => {
    expect(formatRating(4.67)).toBe("4,7");
    expect(formatRating(5)).toBe("5,0");
  });

  it.each([
    [0, "0 ocena"], [1, "1 ocena"], [2, "2 ocene"], [4, "4 ocene"], [5, "5 ocena"], [11, "11 ocena"],
    [12, "12 ocena"], [14, "14 ocena"], [21, "21 ocena"], [22, "22 ocene"], [111, "111 ocena"], [102, "102 ocene"],
  ])("broj ocena %i se pise '%s'", (count, label) => {
    expect(ratingCountLabel(count)).toBe(label);
  });
});

describe("prikaz proseka", () => {
  it("bez ocena pise da ih jos nema", () => {
    render(<RatingSummary average={null} count={0} />);
    expect(screen.getByText("Jos nema ocena")).toBeTruthy();
  });

  it("nepoznat broj ocena ne prikazuje nista (nije isto sto i nula ocena)", () => {
    const { container } = render(<RatingSummary average={undefined} count={undefined} />);
    expect(container.textContent).toBe("");
  });

  it("sa ocenama cita prosek i broj ocena", () => {
    render(<RatingSummary average={4.5} count={2} />);
    expect(screen.getByLabelText("Prosecna ocena 4,5 od 5, 2 ocene")).toBeTruthy();
  });

  it("kartica lokacije prikazuje prosek", () => {
    render(
      <MemoryRouter>
        <LocationCard location={{ ...location, average_rating: 3.25, rating_count: 4 }} />
      </MemoryRouter>
    );
    expect(screen.getByLabelText("Prosecna ocena 3,3 od 5, 4 ocene")).toBeTruthy();
  });

  it("kartica lokacije bez ocena to kaze", () => {
    render(
      <MemoryRouter>
        <LocationCard location={location} />
      </MemoryRouter>
    );
    expect(screen.getByText("Jos nema ocena")).toBeTruthy();
  });
});

describe("ocenjivanje lokacije", () => {
  it("neprijavljenom nudi prijavu, bez zvezdica i bez zahteva", () => {
    renderRating();
    expect(screen.getByRole("link", { name: "Prijavite se" }).getAttribute("href")).toBe("/login");
    expect(screen.queryByRole("button")).toBeNull();
    expect(api.get).not.toHaveBeenCalled();
  });

  it("autor ne moze da oceni sopstvenu lokaciju", () => {
    auth.user = { id: 3 }; // autor lokacije iz fixtures
    renderRating();
    expect(screen.getByText("Ne mozete da ocenite sopstvenu lokaciju.")).toBeTruthy();
    expect(screen.queryByRole("button")).toBeNull();
    expect(api.get).not.toHaveBeenCalled();
  });

  it("prijavljeni vidi svoju raniju ocenu", async () => {
    auth.user = { id: 99 };
    api.get.mockResolvedValue(myRating(3));
    renderRating();
    expect(await screen.findByText("Vasa ocena: 3 od 5")).toBeTruthy();
    expect(api.get).toHaveBeenCalledWith(URL);
    expect(screen.getByRole("button", { name: "Oceni 3 od 5" }).getAttribute("aria-pressed")).toBe("true");
    expect(screen.getByRole("button", { name: "Oceni 2 od 5" }).className).toContain("rating-star-on");
    expect(screen.getByRole("button", { name: "Oceni 4 od 5" }).className).not.toContain("rating-star-on");
  });

  it("bez ocene nema dugmeta za uklanjanje", async () => {
    auth.user = { id: 99 };
    renderRating();
    expect(await screen.findByText("Niste ocenili ovu lokaciju.")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Ukloni ocenu" })).toBeNull();
  });

  it("klik na zvezdicu salje ocenu i javlja novi prosek", async () => {
    auth.user = { id: 99 };
    api.put.mockResolvedValue(myRating(5));
    const user = userEvent.setup();
    renderRating();
    await user.click(await screen.findByRole("button", { name: "Oceni 5 od 5" }));

    expect(api.put).toHaveBeenCalledWith(URL, { value: 5 });
    expect(await screen.findByText("Vasa ocena: 5 od 5")).toBeTruthy();
    expect(onSummaryChange).toHaveBeenCalledWith(7, { average_rating: 4, rating_count: 2, my_rating: 5 });
    expect(toast.success).toHaveBeenCalledWith("Ocena je sacuvana.");
  });

  it("klik na vec izabranu ocenu ne salje nista", async () => {
    auth.user = { id: 99 };
    api.get.mockResolvedValue(myRating(4));
    const user = userEvent.setup();
    renderRating();
    await user.click(await screen.findByRole("button", { name: "Oceni 4 od 5" }));
    expect(api.put).not.toHaveBeenCalled();
  });

  it("greska pri slanju ostavlja staru ocenu i prikazuje poruku", async () => {
    auth.user = { id: 99 };
    api.get.mockResolvedValue(myRating(2));
    api.put.mockRejectedValue({ status: 422, message: "Ocena nije ispravna." });
    const user = userEvent.setup();
    renderRating();
    await user.click(await screen.findByRole("button", { name: "Oceni 5 od 5" }));

    expect((await screen.findByRole("alert")).textContent).toBe("Ocena nije ispravna.");
    expect(screen.getByText("Vasa ocena: 2 od 5")).toBeTruthy();
    expect(onSummaryChange).toHaveBeenCalledTimes(1); // samo pocetno citanje, neuspelo slanje ne menja prosek
  });

  it("greska pri ucitavanju ocene se prikazuje", async () => {
    auth.user = { id: 99 };
    api.get.mockRejectedValue({ status: 500, message: "Server ne radi." });
    renderRating();
    expect((await screen.findByRole("alert")).textContent).toBe("Server ne radi.");
  });

  it("ukloni ocenu brise je i osvezava prosek", async () => {
    auth.user = { id: 99 };
    api.get.mockResolvedValueOnce(myRating(4)).mockResolvedValueOnce(noRating);
    const user = userEvent.setup();
    renderRating();
    await user.click(await screen.findByRole("button", { name: "Ukloni ocenu" }));

    expect(api.delete).toHaveBeenCalledWith(URL);
    expect(await screen.findByText("Niste ocenili ovu lokaciju.")).toBeTruthy();
    expect(onSummaryChange).toHaveBeenCalledWith(7, noRating.data);
    expect(screen.queryByRole("button", { name: "Ukloni ocenu" })).toBeNull();
    expect(toast.success).toHaveBeenCalledWith("Ocena je uklonjena.");
  });

  it("ocena koja je vec obrisana (404) se samo osvezi", async () => {
    auth.user = { id: 99 };
    api.get.mockResolvedValueOnce(myRating(4)).mockResolvedValueOnce(noRating);
    api.delete.mockRejectedValue({ status: 404, message: "Niste ocenili ovu lokaciju." });
    const user = userEvent.setup();
    renderRating();
    await user.click(await screen.findByRole("button", { name: "Ukloni ocenu" }));

    expect(await screen.findByText("Niste ocenili ovu lokaciju.")).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("pocetno citanje javlja svez prosek stranici", async () => {
    auth.user = { id: 99 };
    api.get.mockResolvedValue({ data: { average_rating: 3.5, rating_count: 6, my_rating: null } });
    renderRating();
    await waitFor(() => expect(onSummaryChange).toHaveBeenCalledWith(7, { average_rating: 3.5, rating_count: 6, my_rating: null }));
  });

  it("zakasneli pocetni GET ne prepisuje novu ocenu", async () => {
    auth.user = { id: 99 };
    let finishGet;
    api.get.mockReturnValue(new Promise((resolve) => { finishGet = resolve; }));
    api.put.mockResolvedValue(myRating(5));
    const user = userEvent.setup();
    renderRating();
    await user.click(screen.getByRole("button", { name: "Oceni 5 od 5" }));
    expect(await screen.findByText("Vasa ocena: 5 od 5")).toBeTruthy();

    await act(async () => { finishGet(myRating(2)); }); // stigao tek sada, sa starom ocenom
    expect(screen.getByText("Vasa ocena: 5 od 5")).toBeTruthy();
    expect(onSummaryChange).toHaveBeenCalledTimes(1); // samo ono posle slanja
  });

  it("ocena koja se zavrsi posle prelaska na drugu lokaciju je ne dira", async () => {
    auth.user = { id: 99 };
    let finishPut;
    api.put.mockReturnValue(new Promise((resolve) => { finishPut = resolve; }));
    const other = { ...location, id: 8 };
    const element = (loc) => (
      <MemoryRouter>
        <LocationRating location={loc} onSummaryChange={onSummaryChange} />
      </MemoryRouter>
    );
    const user = userEvent.setup();
    const { rerender } = render(element(location));
    await user.click(await screen.findByRole("button", { name: "Oceni 3 od 5" }));

    rerender(element(other));
    await screen.findByText("Niste ocenili ovu lokaciju.");
    onSummaryChange.mockClear();
    await act(async () => { finishPut(myRating(3)); });

    expect(screen.getByText("Niste ocenili ovu lokaciju.")).toBeTruthy(); // nova lokacija nije dobila staru ocenu
    expect(screen.getByRole("button", { name: "Oceni 3 od 5" }).disabled).toBe(false);
    expect(onSummaryChange).not.toHaveBeenCalled();
    expect(toast.success).not.toHaveBeenCalled();
  });

  it("uspesno brisanje se javlja i kad osvezavanje proseka padne", async () => {
    auth.user = { id: 99 };
    api.get.mockResolvedValueOnce(myRating(4)).mockRejectedValueOnce({ status: 500, message: "Server ne radi." });
    const user = userEvent.setup();
    renderRating();
    await user.click(await screen.findByRole("button", { name: "Ukloni ocenu" }));

    expect(await screen.findByText("Niste ocenili ovu lokaciju.")).toBeTruthy();
    expect(toast.success).toHaveBeenCalledWith("Ocena je uklonjena.");
    expect((await screen.findByRole("alert")).textContent).toContain("prosek nije osvezen");
    expect(onSummaryChange).toHaveBeenCalledTimes(1); // samo pocetno citanje
  });

  it("zvezdice su onemogucene dok traje slanje", async () => {
    auth.user = { id: 99 };
    let finish;
    api.put.mockReturnValue(new Promise((resolve) => { finish = resolve; }));
    const user = userEvent.setup();
    renderRating();
    await user.click(await screen.findByRole("button", { name: "Oceni 1 od 5" }));
    await waitFor(() => expect(screen.getByRole("button", { name: "Oceni 2 od 5" }).disabled).toBe(true));
    finish(myRating(1));
    await waitFor(() => expect(screen.getByRole("button", { name: "Oceni 2 od 5" }).disabled).toBe(false));
  });
});