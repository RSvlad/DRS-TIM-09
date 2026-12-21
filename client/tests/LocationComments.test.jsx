import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import api from "../src/services/api";
import LocationComments from "../src/components/comments/LocationComments";

vi.mock("../src/services/api", () => ({ default: { get: vi.fn(), post: vi.fn(), put: vi.fn() } }));
const auth = { user: null };
vi.mock("../src/hooks/useAuth", () => ({ useAuth: () => auth }));
const toast = { success: vi.fn(), error: vi.fn(), info: vi.fn() };
vi.mock("../src/hooks/useToast", () => ({ useToast: () => toast }));

const URL = "/locations/7/comments";
const comment = (id, extra = {}) => ({
  id,
  location_id: 7,
  title: `Naslov ${id}`,
  text: `Tekst ${id}`,
  image_url: null,
  user: { id: 5, first_name: "Marko", last_name: "Markovic" },
  created_at: "2026-12-10T10:00:00",
  ...extra,
});
const pageOf = (items, { page = 1, pages = 1, total = items.length } = {}) => ({
  data: { items, page, per_page: 10, total, pages },
});

const renderComments = (locationId = 7) =>
  render(
    <MemoryRouter>
      <LocationComments locationId={locationId} />
    </MemoryRouter>
  );

const fill = async (user, title, text) => {
  if (title) await user.type(screen.getByLabelText("Naslov"), title);
  if (text) await user.type(screen.getByLabelText("Komentar"), text);
};

beforeEach(() => {
  auth.user = null;
  api.get.mockReset().mockResolvedValue(pageOf([]));
  api.post.mockReset();
  api.put.mockReset();
  Object.values(toast).forEach((fn) => fn.mockReset());
});

describe("lista komentara", () => {
  it("prikazuje komentare: naslov, ko, tekst i sliku ulova", async () => {
    api.get.mockResolvedValue(pageOf([comment(2, { image_url: "/uploads/9" }), comment(1)]));
    renderComments();
    expect(await screen.findByRole("heading", { name: "Naslov 2" })).toBeTruthy();
    expect(screen.getByText("Tekst 2")).toBeTruthy();
    expect(screen.getAllByText(/Marko Markovic/)).toHaveLength(2);
    expect(screen.getByRole("img", { name: 'Slika ulova uz komentar "Naslov 2"' }).getAttribute("src")).toContain("/uploads/9");
    expect(screen.getAllByRole("img")).toHaveLength(1); // drugi komentar nema sliku
    expect(screen.getByRole("heading", { name: "Komentari (2)" })).toBeTruthy();
    expect(api.get).toHaveBeenCalledWith(URL, { params: { page: 1, per_page: 10 } });
  });

  it("bez komentara to kaze", async () => {
    renderComments();
    expect(await screen.findByText("Jos nema komentara.")).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Komentari" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Prikazi jos komentara" })).toBeNull();
  });

  it("dugme 'Prikazi jos' dodaje sledecu stranu ispod i nestaje na poslednjoj", async () => {
    api.get
      .mockResolvedValueOnce(pageOf([comment(3), comment(2)], { page: 1, pages: 2, total: 3 }))
      .mockResolvedValueOnce(pageOf([comment(1)], { page: 2, pages: 2, total: 3 }));
    const user = userEvent.setup();
    renderComments();
    await user.click(await screen.findByRole("button", { name: "Prikazi jos komentara" }));

    expect(await screen.findByRole("heading", { name: "Naslov 1" })).toBeTruthy();
    expect(api.get).toHaveBeenLastCalledWith(URL, { params: { page: 2, per_page: 10 } });
    expect(screen.getAllByRole("heading", { level: 3 }).map((h) => h.textContent)).toEqual(["Naslov 3", "Naslov 2", "Naslov 1"]);
    expect(screen.queryByRole("button", { name: "Prikazi jos komentara" })).toBeNull();
  });

  it("komentar koji je stigao i na sledecoj strani se ne duplira", async () => {
    api.get
      .mockResolvedValueOnce(pageOf([comment(3), comment(2)], { page: 1, pages: 2, total: 3 }))
      .mockResolvedValueOnce(pageOf([comment(2), comment(1)], { page: 2, pages: 2, total: 3 }));
    const user = userEvent.setup();
    renderComments();
    await user.click(await screen.findByRole("button", { name: "Prikazi jos komentara" }));
    await screen.findByRole("heading", { name: "Naslov 1" });
    expect(screen.getAllByRole("heading", { name: "Naslov 2" })).toHaveLength(1);
  });

  it("greska pri ucitavanju se prikazuje i moze da se ponovi", async () => {
    api.get.mockRejectedValueOnce({ status: 500, message: "Server ne radi." }).mockResolvedValueOnce(pageOf([comment(1)]));
    const user = userEvent.setup();
    renderComments();
    expect((await screen.findByRole("alert")).textContent).toContain("Server ne radi.");
    await user.click(screen.getByRole("button", { name: "Pokusaj ponovo" }));
    expect(await screen.findByRole("heading", { name: "Naslov 1" })).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("druga lokacija ucitava svoje komentare, a ne dodaje na stare", async () => {
    api.get.mockResolvedValueOnce(pageOf([comment(1)])).mockResolvedValueOnce(pageOf([comment(8, { location_id: 8 })]));
    const element = (id) => (
      <MemoryRouter>
        <LocationComments locationId={id} />
      </MemoryRouter>
    );
    const { rerender } = render(element(7));
    await screen.findByRole("heading", { name: "Naslov 1" });
    rerender(element(8));
    expect(await screen.findByRole("heading", { name: "Naslov 8" })).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "Naslov 1" })).toBeNull();
    expect(api.get).toHaveBeenLastCalledWith("/locations/8/comments", { params: { page: 1, per_page: 10 } });
  });
});

describe("forma za komentar", () => {
  it("neprijavljenom nudi prijavu umesto forme", async () => {
    renderComments();
    expect(await screen.findByRole("link", { name: "Prijavite se" }).then((a) => a.getAttribute("href"))).toBe("/login");
    expect(screen.queryByLabelText("Naslov")).toBeNull();
  });

  it("prazna polja se ne salju", async () => {
    auth.user = { id: 99 };
    const user = userEvent.setup();
    renderComments();
    await user.click(await screen.findByRole("button", { name: "Objavi komentar" }));

    expect(screen.getAllByText("Polje je obavezno.")).toHaveLength(2);
    expect(screen.getByRole("alert").textContent).toBe("Ispravite oznacena polja.");
    expect(api.post).not.toHaveBeenCalled();
  });

  it("razmaci umesto teksta se ne prihvataju", async () => {
    auth.user = { id: 99 };
    const user = userEvent.setup();
    renderComments();
    await screen.findByLabelText("Naslov");
    await fill(user, "   ", "   ");
    await user.click(screen.getByRole("button", { name: "Objavi komentar" }));
    expect(api.post).not.toHaveBeenCalled();
  });

  it("slika pogresnog formata se odbija pre slanja", async () => {
    auth.user = { id: 99 };
    const user = userEvent.setup({ applyAccept: false });
    renderComments();
    await screen.findByLabelText("Naslov");
    await fill(user, "Naslov", "Tekst");
    await user.upload(screen.getByLabelText("Slika ulova (neobavezno)"), new File(["x"], "a.txt", { type: "text/plain" }));
    await user.click(screen.getByRole("button", { name: "Objavi komentar" }));

    expect(screen.getByText("Dozvoljeni formati slike: JPEG, PNG, GIF i WebP.")).toBeTruthy();
    expect(api.post).not.toHaveBeenCalled();
  });

  it("objava salje ociscen tekst, stavlja komentar na vrh i prazni formu", async () => {
    auth.user = { id: 99 };
    api.get.mockResolvedValue(pageOf([comment(1)]));
    api.post.mockResolvedValue({ data: { comment: comment(2, { title: "Novi", text: "Moj tekst" }) } });
    const user = userEvent.setup();
    renderComments();
    await screen.findByRole("heading", { name: "Naslov 1" });
    await fill(user, "  Novi ", " Moj tekst ");
    await user.click(screen.getByRole("button", { name: "Objavi komentar" }));

    expect(api.post).toHaveBeenCalledWith(URL, { title: "Novi", text: "Moj tekst" });
    expect(api.put).not.toHaveBeenCalled(); // bez slike nema drugog zahteva
    await waitFor(() => expect(screen.getAllByRole("heading", { level: 3 }).map((h) => h.textContent)).toEqual(["Novi", "Naslov 1"]));
    expect(screen.getByRole("heading", { name: "Komentari (2)" })).toBeTruthy();
    expect(screen.getByLabelText("Naslov").value).toBe("");
    expect(screen.getByLabelText("Komentar").value).toBe("");
    expect(toast.success).toHaveBeenCalledWith("Komentar je objavljen.");
  });

  it("slika ulova se salje posle komentara i prikazuje u listi", async () => {
    auth.user = { id: 99 };
    api.post.mockResolvedValue({ data: { comment: comment(2) } });
    api.put.mockResolvedValue({ data: { comment: comment(2, { image_url: "/uploads/4" }) } });
    const user = userEvent.setup();
    renderComments();
    await screen.findByLabelText("Naslov");
    await fill(user, "Naslov", "Tekst");
    await user.upload(screen.getByLabelText("Slika ulova (neobavezno)"), new File(["x"], "ulov.png", { type: "image/png" }));
    await user.click(screen.getByRole("button", { name: "Objavi komentar" }));

    expect(await screen.findByRole("img", { name: /Slika ulova uz komentar/ })).toBeTruthy();
    const [url, body] = api.put.mock.calls[0];
    expect(url).toBe("/locations/7/comments/2/image");
    expect(body.get("file").name).toBe("ulov.png");
  });

  it("komentar ostaje i kad slika ne uspe", async () => {
    auth.user = { id: 99 };
    api.post.mockResolvedValue({ data: { comment: comment(2) } });
    api.put.mockRejectedValue({ status: 413, message: "Slika je prevelika." });
    const user = userEvent.setup();
    renderComments();
    await screen.findByLabelText("Naslov");
    await fill(user, "Naslov", "Tekst");
    await user.upload(screen.getByLabelText("Slika ulova (neobavezno)"), new File(["x"], "ulov.png", { type: "image/png" }));
    await user.click(screen.getByRole("button", { name: "Objavi komentar" }));

    expect(await screen.findByRole("heading", { name: "Naslov 2" })).toBeTruthy();
    expect(toast.error).toHaveBeenCalledWith("Komentar je sacuvan, ali slika nije: Slika je prevelika.");
    expect(screen.queryByRole("img")).toBeNull();
  });

  it("greske validacije sa servera se prikazuju uz polja, a uneto ostaje", async () => {
    auth.user = { id: 99 };
    api.post.mockRejectedValue({ status: 422, message: "Uneti podaci nisu ispravni.", details: { text: "Vrednost sadrzi nedozvoljen znak." } });
    const user = userEvent.setup();
    renderComments();
    await screen.findByLabelText("Naslov");
    await fill(user, "Naslov", "Tekst");
    await user.click(screen.getByRole("button", { name: "Objavi komentar" }));

    expect(await screen.findByText("Vrednost sadrzi nedozvoljen znak.")).toBeTruthy();
    expect(screen.getByLabelText("Naslov").value).toBe("Naslov");
    expect(screen.queryByRole("heading", { name: "Naslov" })).toBeNull();
  });

  it("opsta greska pri slanju se prikazuje i dugme se vraca", async () => {
    auth.user = { id: 99 };
    api.post.mockRejectedValue({ status: 404, message: "Lokacija ne postoji." });
    const user = userEvent.setup();
    renderComments();
    await screen.findByLabelText("Naslov");
    await fill(user, "Naslov", "Tekst");
    await user.click(screen.getByRole("button", { name: "Objavi komentar" }));

    const form = screen.getByRole("form", { name: "Novi komentar" });
    expect((await within(form).findByRole("alert")).textContent).toBe("Lokacija ne postoji.");
    expect(screen.getByRole("button", { name: "Objavi komentar" }).disabled).toBe(false);
  });

  it("dugme je onemoguceno dok traje slanje, pa nema duplog komentara", async () => {
    auth.user = { id: 99 };
    let finish;
    api.post.mockReturnValue(new Promise((resolve) => { finish = resolve; }));
    const user = userEvent.setup();
    renderComments();
    await screen.findByLabelText("Naslov");
    await fill(user, "Naslov", "Tekst");
    await user.click(screen.getByRole("button", { name: "Objavi komentar" }));
    expect(screen.getByRole("button", { name: "Slanje..." }).disabled).toBe(true);
    await user.click(screen.getByRole("button", { name: "Slanje..." }));
    expect(api.post).toHaveBeenCalledTimes(1);
    finish({ data: { comment: comment(2) } });
    expect(await screen.findByRole("heading", { name: "Naslov 2" })).toBeTruthy();
  });
});
