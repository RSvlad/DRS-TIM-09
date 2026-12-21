import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import api from "../src/services/api";
import FollowButton from "../src/components/follow/FollowButton";

const auth = { user: null };
const toast = { success: vi.fn(), error: vi.fn() };
const renderFollow = () => render(<MemoryRouter><FollowButton locationId={7} /></MemoryRouter>);
vi.mock("../src/services/api", () => ({ default: { get: vi.fn(), post: vi.fn(), delete: vi.fn() } }));
vi.mock("../src/hooks/useAuth", () => ({ useAuth: () => auth }));
vi.mock("../src/hooks/useToast", () => ({ useToast: () => toast }));

beforeEach(() => {
  auth.user = { id: 1 };
  api.get.mockReset().mockResolvedValue({ data: { following: false } });
  api.post.mockReset().mockResolvedValue({ data: { following: true } });
  api.delete.mockReset().mockResolvedValue({ data: { following: false } });
  toast.success.mockClear();
  toast.error.mockClear();
});

describe("pracenje lokacije", () => {
  it("nudi prijavu neprijavljenom korisniku", () => {
    auth.user = null;
    renderFollow();
    expect(screen.getByRole("link", { name: "Prijavi se za pracenje" }).getAttribute("href")).toBe("/login");
    expect(api.get).not.toHaveBeenCalled();
  });

  it("prikazuje dugme kada postoji korisnik bez lokalnog id-ja", async () => {
    auth.user = { first_name: "Petar" };
    renderFollow();
    expect(await screen.findByRole("button", { name: "Prati" })).toBeTruthy();
    expect(api.get).toHaveBeenCalledWith("/locations/7/follow");
  });

  it("prati i otprati lokaciju", async () => {
    const user = userEvent.setup();
    renderFollow();
    await user.click(await screen.findByRole("button", { name: "Prati" }));
    expect(api.post).toHaveBeenCalledWith("/locations/7/follow");
    await user.click(await screen.findByRole("button", { name: "Otprati" }));
    expect(api.delete).toHaveBeenCalledWith("/locations/7/follow");
    expect(await screen.findByRole("button", { name: "Prati" })).toBeTruthy();
  });

  it("zadrzava stanje ako izmena ne uspe", async () => {
    api.get.mockResolvedValue({ data: { following: true } });
    api.delete.mockRejectedValue({ message: "Greska" });
    const user = userEvent.setup();
    renderFollow();
    await user.click(await screen.findByRole("button", { name: "Otprati" }));
    expect(await screen.findByRole("button", { name: "Otprati" })).toBeTruthy();
    expect(toast.error).toHaveBeenCalledWith("Greska");
  });

  it("omogucava ponovno ucitavanje posle greske", async () => {
    api.get.mockRejectedValueOnce({ message: "Server nije dostupan" });
    const user = userEvent.setup();
    renderFollow();
    expect(await screen.findByRole("alert")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Pokusaj ponovo" }));
    expect(await screen.findByRole("button", { name: "Prati" })).toBeTruthy();
  });

  it("nudi prijavu kada ucitavanje vrati 401", async () => {
    api.get.mockRejectedValueOnce({ status: 401, message: "Prijava je potrebna." });
    renderFollow();
    expect((await screen.findByRole("link", { name: "Prijavi se za pracenje" })).getAttribute("href")).toBe("/login");
    expect(screen.queryByRole("button", { name: "Ucitavanje..." })).toBeNull();
  });

  it("nudi prijavu kada promena pracenja vrati 401", async () => {
    api.post.mockRejectedValueOnce({ status: 401, message: "Prijava je potrebna." });
    const user = userEvent.setup();
    renderFollow();
    await user.click(await screen.findByRole("button", { name: "Prati" }));
    expect(await screen.findByRole("link", { name: "Prijavi se za pracenje" })).toBeTruthy();
  });
});
