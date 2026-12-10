import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import axe from "axe-core";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";

const AXE_OPTIONS = {
  rules: {
    // jsdom does not implement HTMLCanvasElement.prototype.getContext for contrast checks
    "color-contrast": { enabled: false },
  },
};

const MOCK_STATE = {
  orders: [
    {
      id: "ord_01",
      message: "Urgent: 35 people at Malakpet need water",
      language: "en",
      node: "malakpet",
      items: { water: 35 },
      people: 35,
      vulnerable: true,
      urgency: "high",
      status: "awaiting_approval",
      priority_score: 35,
      duplicate_of: null,
    },
  ],
  vehicles: [
    {
      id: "veh_01",
      node: "kachiguda",
      current_node: "kachiguda",
      capacity: 80,
      status: "idle",
      progress_pct: 0,
    },
  ],
  suppliers: [
    {
      id: "sup_begum",
      name: "Begum Bazaar Relief Depot (Simulated)",
      node: "begum_bazaar",
      stock: { water: 120 },
      prep_minutes: 8,
      active: true,
    },
  ],
  hazards: [],
  plans: [
    {
      id: "plan_01",
      order_id: "ord_01",
      supplier_ids: ["sup_begum"],
      vehicle_id: "veh_01",
      route: ["kachiguda", "chaderghat_north", "chaderghat_south", "malakpet"],
      previous_route: [],
      eta_minutes: 19,
      explanation: "Selected Begum Bazaar depot as fastest safe route.",
      status: "awaiting_approval",
      rejection_reason: null,
      driver_message: "",
      requester_message: "",
    },
  ],
  events: [
    {
      time: "2026-12-10T06:00:00Z",
      agent: "System",
      action: "demo_seeded",
      detail: "Seeded demo",
    },
  ],
  graph: {
    nodes: [
      { id: "kachiguda", name: "Kachiguda Depot", lat: 17.388, lng: 78.497, kind: "depot", zone: "Z5" },
      { id: "begum_bazaar", name: "Begum Bazaar Depot", lat: 17.376, lng: 78.471, kind: "supplier", zone: "Z2" },
      { id: "chaderghat_north", name: "Chaderghat North", lat: 17.377, lng: 78.492, kind: "junction", zone: "Z3" },
      { id: "chaderghat_south", name: "Chaderghat South", lat: 17.372, lng: 78.493, kind: "shelter", zone: "Z3" },
      { id: "malakpet", name: "Malakpet Hospital", lat: 17.372, lng: 78.504, kind: "hospital", zone: "Z3" },
    ],
    edges: [
      { id: "e39", from: "chaderghat_north", to: "chaderghat_south", travel_minutes: 3, distance_km: 0.8, zone: "Z3", label: "Chaderghat Bridge" },
      { id: "e40", from: "chaderghat_north", to: "kachiguda", travel_minutes: 4, distance_km: 1.5, zone: "Z5", label: "Chaderghat-Kachiguda" },
      { id: "e42", from: "chaderghat_south", to: "malakpet", travel_minutes: 4, distance_km: 1.3, zone: "Z3", label: "Chaderghat-Malakpet" },
    ],
  },
  ai_disabled: false,
};

describe("Flood Disaster Management UI accessibility and interactions", () => {
  beforeEach(() => {
    window.fetch = vi.fn((url) => {
      if (url.includes("/api/state")) {
        return Promise.resolve({ ok: true, json: () => Promise.resolve(MOCK_STATE) });
      }
      if (url.includes("/api/weather")) {
        return Promise.resolve({
          ok: true,
          json: () =>
            Promise.resolve({
              temperature_c: 27,
              precipitation_mm: 5,
              river_discharge_m3s: 95,
              flood_risk: "elevated",
              source: "open-meteo",
            }),
        });
      }
      return Promise.resolve({
        ok: true,
        json: () => Promise.resolve({ maxRequestChars: 600 }),
      });
    });
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("renders dashboard with zero axe accessibility violations", async () => {
    const { container } = render(<App />);
    await waitFor(() => expect(screen.getByText("Why This Plan (plan_01)")).toBeTruthy());
    const results = await axe.run(container, AXE_OPTIONS);
    expect(results.violations).toEqual([]);
  });

  it("supports map zoom in, zoom out, and reset controls", async () => {
    render(<App />);
    await waitFor(() => expect(screen.getByText("100%")).toBeTruthy());

    fireEvent.click(screen.getByRole("button", { name: "Zoom in map" }));
    expect(screen.getByText("125%")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Zoom out map" }));
    expect(screen.getByText("100%")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Zoom in map" }));
    fireEvent.click(screen.getByRole("button", { name: "Reset map zoom" }));
    expect(screen.getByText("100%")).toBeTruthy();
  });

  it("navigates to Privacy Policy and Terms cleanly with zero axe violations", async () => {
    const { container } = render(<App />);
    await waitFor(() => expect(screen.getByText("Why This Plan (plan_01)")).toBeTruthy());

    fireEvent.click(screen.getByRole("button", { name: "Privacy Policy" }));
    expect(screen.getByRole("heading", { name: "Privacy Policy" })).toBeTruthy();
    expect((await axe.run(container, AXE_OPTIONS)).violations).toEqual([]);

    fireEvent.click(screen.getByRole("button", { name: "Terms" }));
    expect(screen.getByRole("heading", { name: "Terms and Conditions" })).toBeTruthy();
    expect((await axe.run(container, AXE_OPTIONS)).violations).toEqual([]);
  });
});
