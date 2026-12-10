import { describe, expect, it } from "vitest";
import {
  formatDeliveryMinMaxFooter,
  getMaxEstimatedDeliveryLabel,
  getMinMaxEstimatedDeliveryLabels,
  parseEstimatedDelivery,
} from "../estimatedDelivery";

describe("parseEstimatedDelivery", () => {
  it("acepta plazos simples con días, semanas y meses", () => {
    expect(parseEstimatedDelivery("2 semanas")?.days).toBe(14);
    expect(parseEstimatedDelivery("2 días")?.days).toBe(2);
    expect(parseEstimatedDelivery("1 mes")?.days).toBe(28);
  });

  it("acepta sufijos hábiles y corridos", () => {
    expect(parseEstimatedDelivery("2 semanas hábiles")?.days).toBe(14);
    expect(parseEstimatedDelivery("15-20 días hábiles")?.days).toBe(20);
    expect(parseEstimatedDelivery("10 días corridos")?.days).toBe(10);
  });

  it("acepta rangos y expone minDays/maxDays", () => {
    const range = parseEstimatedDelivery("15-20 días");
    expect(range?.minDays).toBe(15);
    expect(range?.maxDays).toBe(20);
    expect(range?.days).toBe(20);
    expect(parseEstimatedDelivery("15–20 días")?.maxDays).toBe(20);
  });

  it("rechaza textos compuestos o con residual no reconocido", () => {
    expect(parseEstimatedDelivery("2 semanas o 1 mes")).toBeNull();
    expect(parseEstimatedDelivery("aprox 2 semanas")).toBeNull();
    expect(parseEstimatedDelivery("2 semanas aproximadamente")).toBeNull();
    expect(parseEstimatedDelivery("1 mes y medio")).toBeNull();
  });
});

describe("getMaxEstimatedDeliveryLabel", () => {
  it("devuelve el texto del plazo máximo cuando todos son interpretables", () => {
    expect(
      getMaxEstimatedDeliveryLabel(["2 semanas", "2 días", "1 mes"])
    ).toBe("1 mes");
  });

  it("no muestra plazo general si hay algún valor no interpretable", () => {
    expect(
      getMaxEstimatedDeliveryLabel(["1 mes", "2 semanas o 1 mes"])
    ).toBeNull();
    expect(
      getMaxEstimatedDeliveryLabel(["2 semanas aproximadamente"])
    ).toBeNull();
  });

  it("ignora vacíos y no genera label si no hay plazos", () => {
    expect(getMaxEstimatedDeliveryLabel(["", "  ", null, undefined])).toBeNull();
    expect(getMaxEstimatedDeliveryLabel(["", "3 días"])).toBe("3 días");
  });
});

describe("getMinMaxEstimatedDeliveryLabels", () => {
  it("devuelve mínimo y máximo entre ítems", () => {
    expect(
      getMinMaxEstimatedDeliveryLabels(["30 DIAS", "15 dias", "30 DIAS"])
    ).toEqual({ min: "15 dias", max: "30 DIAS" });
  });

  it("usa extremos de rangos para min/máx globales", () => {
    expect(
      getMinMaxEstimatedDeliveryLabels(["2 días", "15-20 días"])
    ).toEqual({ min: "2 días", max: "15-20 días" });
  });

  it("si todos son iguales, min y max comparten label", () => {
    expect(getMinMaxEstimatedDeliveryLabels(["10 días", "10 días"])).toEqual({
      min: "10 días",
      max: "10 días",
    });
  });

  it("retorna null con valor no interpretable", () => {
    expect(
      getMinMaxEstimatedDeliveryLabels(["10 días", "aprox 1 mes"])
    ).toBeNull();
  });
});

describe("formatDeliveryMinMaxFooter", () => {
  it("formatea mínimo y máximo distintos", () => {
    expect(formatDeliveryMinMaxFooter(["15 dias", "30 DIAS"])).toBe(
      "Tiempo de entrega: mínimo 15 dias — máximo 30 DIAS"
    );
  });

  it("colapsa cuando min y max son el mismo label", () => {
    expect(formatDeliveryMinMaxFooter(["30 DIAS", "30 DIAS"])).toBe(
      "Tiempo de entrega: 30 DIAS"
    );
  });
});
