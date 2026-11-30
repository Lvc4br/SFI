import test from "node:test";
import assert from "node:assert/strict";
import { formatMoney, parseDecimal, parseMoney } from "../src/finance-utils.js";

test("parseMoney accepts Brazilian thousands and decimal separators", () => {
  assert.equal(parseMoney("1.234,56"), 1234.56);
  assert.equal(parseMoney("12.345.678,90"), 12345678.9);
  assert.equal(parseMoney(" R$ 1.234,50 "), 1234.5);
});

test("parseMoney accepts plain and dot-decimal input", () => {
  assert.equal(parseMoney("1234"), 1234);
  assert.equal(parseMoney("1234.56"), 1234.56);
  assert.equal(parseMoney("0,99"), 0.99);
  assert.equal(parseMoney("-12,50"), -12.5);
});

test("parseMoney rejects malformed or ambiguous values instead of silently changing them", () => {
  for (const value of ["", "abc", "1,2,3", "12.34,56", "1.2345", "1.234.56", "12,345"]) {
    assert.ok(Number.isNaN(parseMoney(value)), `expected NaN for ${value}`);
  }
});

test("formatMoney formats BRL and safely handles invalid values", () => {
  assert.match(formatMoney(1234.5), /1\.234,50/);
  assert.equal(formatMoney(Number.NaN), "—");
});


test("parseDecimal preserves fractional precision for quantities and quotes", () => {
  assert.equal(parseDecimal("0,00000001"), 0.00000001);
  assert.equal(parseDecimal("1.23456789"), 1.23456789);
  assert.equal(parseDecimal("1.234,5678"), 1234.5678);
  assert.ok(Number.isNaN(parseDecimal("1,2,3")));
  assert.ok(Number.isNaN(parseDecimal("1.123456789")));
});
