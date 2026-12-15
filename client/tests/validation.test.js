import { describe, expect, it } from "vitest";
import { integerInRange, numberInRange, parseNumber, selection } from "../src/services/validation";

describe("validacija lokacije", () => {
  it("broj u opsegu prihvata zarez, a odbija prazno, tekst i van opsega", () => {
    const range = { min: -90, max: 90 };
    expect(numberInRange("44,8", range)).toBeNull();
    expect(parseNumber(" 44,8 ")).toBe(44.8);
    for (const bad of ["", "abc", "91", "-91"]) expect(numberInRange(bad, range)).toBeTruthy();
  });

  it("ceo broj odbija decimale", () => {
    expect(integerInRange("3", { min: 1, max: 20 })).toBeNull();
    expect(integerInRange("2.5", { min: 1, max: 20 })).toBeTruthy();
  });

  it("izbor vrsta ima donju i gornju granicu", () => {
    const range = { min: 1, max: 2 };
    expect(selection([1], range)).toBeNull();
    expect(selection([], range)).toBeTruthy();
    expect(selection([1, 2, 3], range)).toBeTruthy();
  });
});
