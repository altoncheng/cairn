import { describe, expect, it } from "vitest";
import { hello } from "../src/hello";

describe("hello", () => {
  it("greets by name", () => {
    expect(hello("tides")).toBe("hello, tides");
  });
});
