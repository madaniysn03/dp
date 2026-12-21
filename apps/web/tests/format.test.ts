import { describe, expect, it } from "vitest";
import { formatDecimal, formatMoney, formatPercentFromRatio } from "@/lib/format";

const S = "\u202f";

describe("formatMoney", () => {
  it("formate les montants sans flottant", () => {
    expect(formatMoney("17430.00")).toBe(`17${S}430,00${S}DH`);
    expect(formatMoney("3680")).toBe(`3${S}680,00${S}DH`);
    expect(formatMoney("1234567.5")).toBe(`1${S}234${S}567,50${S}DH`);
    expect(formatMoney("0.10")).toBe(`0,10${S}DH`);
  });
  it("affiche les négatifs avec un vrai signe moins", () => {
    expect(formatMoney("-125.00")).toBe(`−125,00${S}DH`);
    expect(formatMoney("-0.00")).toBe(`0,00${S}DH`);
  });
  it("n'invente jamais un zéro pour une valeur inconnue", () => {
    expect(formatMoney(null)).toBe("—");
    expect(formatMoney(undefined)).toBe("—");
    expect(formatMoney("NaN")).toBe("—");
    expect(formatMoney("Infinity")).toBe("—");
  });
  it("conserve la précision au-delà des flottants", () => {
    expect(formatDecimal("9999999999999999.99")).toBe(`9${S}999${S}999${S}999${S}999${S}999,99`);
  });
});

describe("formatPercentFromRatio", () => {
  it("convertit un ratio en pourcentage", () => {
    expect(formatPercentFromRatio("0.7000")).toBe(`70,0${S}%`);
    expect(formatPercentFromRatio("0.2111", 2)).toBe(`21,11${S}%`);
    expect(formatPercentFromRatio("1")).toBe(`100,0${S}%`);
    expect(formatPercentFromRatio(null)).toBe("—");
  });
  it("arrondit au demi supérieur", () => {
    expect(formatPercentFromRatio("0.7049")).toBe(`70,5${S}%`);
    expect(formatPercentFromRatio("0.21105", 2)).toBe(`21,11${S}%`);
    expect(formatDecimal("9.995")).toBe("10,00");
    expect(formatDecimal("0.004")).toBe("0,00");
    expect(formatDecimal("999.999")).toBe(`1${S}000,00`);
  });
});

import { parseMoneyInput } from "../lib/money-input";

describe("parseMoneyInput", () => {
  it("accepte virgule et point, refuse le reste", () => {
    expect(parseMoneyInput("249,5")).toEqual({ ok: true, value: "249.50" });
    expect(parseMoneyInput(" 1 249.00 DH")).toEqual({ ok: true, value: "1249.00" });
    expect(parseMoneyInput("")).toEqual({ ok: true, value: null });
    expect(parseMoneyInput("-3").ok).toBe(false);
    expect(parseMoneyInput("1,234").ok).toBe(false);
    expect(parseMoneyInput("abc").ok).toBe(false);
  });
});
