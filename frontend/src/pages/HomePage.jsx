import { useCallback, useEffect, useRef, useState } from "react";
import AgentLog from "../components/AgentLog";
import FleetAndSuppliers from "../components/FleetAndSuppliers";
import MusiMap from "../components/MusiMap";
import OrderQueue from "../components/OrderQueue";
import PlanApprovalPanel from "../components/PlanApprovalPanel";
import RequestForm from "../components/RequestForm";
import SimulationControls from "../components/SimulationControls";

async function apiJson(url, options) {
  const res = await fetch(url, options);
  const body = await res.json();
  if (!res.ok) {
    throw new Error(body.detail || `Request failed (${res.status})`);
  }
  return body;
}

export default function HomePage() {
  const [state, setState] = useState(null);
  const [events, setEvents] = useState([]);
  const [weather, setWeather] = useState(null);
  const [maxChars, setMaxChars] = useState(600);
  const [selectedOrderId, setSelectedOrderId] = useState(null);
  const [liveNotice, setLiveNotice] = useState("");
  const [errorMsg, setErrorMsg] = useState("");
  const [busy, setBusy] = useState(false);
  const mutatedRef = useRef(false);

  const refreshAll = useCallback(async () => {
    try {
      const [stateData, weatherData, configData] = await Promise.all([
        apiJson("/api/state"),
        apiJson("/api/weather"),
        apiJson("/api/config"),
      ]);
      const isStaleColdInstance =
        mutatedRef.current &&
        stateData.hazards?.length === 0 &&
        stateData.orders?.length <= 2;

      if (!isStaleColdInstance) {
        setState(stateData);
        setEvents(stateData.events || []);
        setSelectedOrderId((curr) => {
          if (curr && stateData.orders?.some((o) => o.id === curr)) return curr;
          return stateData.orders?.[0]?.id || null;
        });
      }
      setWeather(weatherData);
      setMaxChars(configData.maxRequestChars || 600);
    } catch (err) {
      setErrorMsg(err.message);
    }
  }, []);

  useEffect(() => {
    refreshAll();
    const timer = window.setInterval(refreshAll, 15000);
    return () => window.clearInterval(timer);
  }, [refreshAll]);

  async function runAction(fn, noticeText) {
    setBusy(true);
    setErrorMsg("");
    try {
      const result = await fn();
      mutatedRef.current = true;
      if (result?.state) {
        setState(result.state);
        if (result.state.events) {
          setEvents(result.state.events);
        }
      } else {
        const eventsData = await apiJson("/api/events");
        setEvents(eventsData.events || []);
      }
      setLiveNotice(noticeText);
      return result;
    } catch (err) {
      setErrorMsg(err.message);
      setLiveNotice(`Error: ${err.message}`);
      return null;
    } finally {
      setBusy(false);
    }
  }

  async function handleSubmitRequest(message, node) {
    const res = await runAction(
      () =>
        apiJson("/api/requests", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ message, node }),
        }),
      "Submitted new relief request and generated plan."
    );
    if (res?.order?.id) {
      setSelectedOrderId(res.order.id);
    }
  }

  async function handleAddFlood(zone) {
    const res = await runAction(
      () =>
        apiJson("/api/hazards", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            zone,
            severity: "high",
            label: `Simulated flood in zone ${zone}`,
          }),
        }),
      `Simulated flood added in zone ${zone}. Affected orders re-planned.`
    );
    if (res?.affectedOrders?.length) {
      setLiveNotice(
        `Flood in zone ${zone}: re-planned ${res.affectedOrders.join(", ")}.`
      );
    }
  }

  async function handleToggleSupplier(supplierId) {
    await runAction(
      () =>
        apiJson(`/api/suppliers/${supplierId}/cutoff`, {
          method: "POST",
        }),
      `Updated supplier ${supplierId} availability and checked affected orders.`
    );
  }

  async function handleToggleAi(disabled) {
    await runAction(
      async () => {
        await apiJson("/api/config/ai", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ disabled }),
        });
        return { state: await apiJson("/api/state") };
      },
      disabled ? "AI disabled: deterministic fallback active." : "Gemini AI enabled."
    );
  }

  async function handleApprovePlan(planId) {
    await runAction(
      () =>
        apiJson(`/api/plans/${planId}/approve`, {
          method: "POST",
        }),
      `Approved ${planId} and dispatched relief vehicle.`
    );
  }

  async function handleRejectPlan(planId) {
    await runAction(
      () =>
        apiJson(`/api/plans/${planId}/reject`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ reason: "Rejected by human coordinator" }),
        }),
      `Rejected ${planId} and released reserved stock.`
    );
  }

  async function handleReset() {
    const res = await runAction(
      () => apiJson("/api/reset", { method: "POST" }),
      "Demo state reset to initial simulated scenario."
    );
    mutatedRef.current = false;
    if (res?.state?.orders?.[0]) {
      setSelectedOrderId(res.state.orders[0].id);
    }
  }

  const orders = state?.orders || [];
  const plans = state?.plans || [];
  const selectedOrder = orders.find((o) => o.id === selectedOrderId) || orders[0] || null;
  const plansForSelected = selectedOrder
    ? plans.filter((p) => p.order_id === selectedOrder.id)
    : [];
  const activePlanOnMap =
    plansForSelected.find((p) => p.status === "awaiting_approval" || p.status === "approved") ||
    plansForSelected[plansForSelected.length - 1] ||
    null;

  return (
    <main id="main-content" className="dashboard-grid" tabIndex={-1}>
      <div className="sr-live" aria-live="polite" role="status">
        {liveNotice}
      </div>

      {errorMsg && (
        <div className="alert-box alert-hazard full-span" role="alert">
          {errorMsg}
        </div>
      )}

      <div className="full-span">
        <SimulationControls
          suppliers={state?.suppliers || []}
          aiDisabled={Boolean(state?.ai_disabled)}
          onAddFlood={handleAddFlood}
          onToggleSupplier={handleToggleSupplier}
          onToggleAi={handleToggleAi}
          onReset={handleReset}
          busy={busy}
        />
      </div>

      <div className="col-main">
        <MusiMap
          graph={state?.graph}
          hazards={state?.hazards || []}
          activePlan={activePlanOnMap}
          vehicles={state?.vehicles || []}
          suppliers={state?.suppliers || []}
        />
        <RequestForm
          nodes={state?.graph?.nodes || []}
          maxChars={maxChars}
          onSubmit={handleSubmitRequest}
          busy={busy}
        />
        <FleetAndSuppliers
          vehicles={state?.vehicles || []}
          suppliers={state?.suppliers || []}
          weather={weather}
        />
      </div>

      <aside className="col-side" aria-label="Order queue, plan approval, and agent log">
        <OrderQueue
          orders={orders}
          selectedOrderId={selectedOrder?.id || null}
          onSelectOrder={setSelectedOrderId}
        />
        <PlanApprovalPanel
          order={selectedOrder}
          plansForOrder={plansForSelected}
          onApprove={handleApprovePlan}
          onReject={handleRejectPlan}
          busy={busy}
        />
        <AgentLog events={events} />
      </aside>
    </main>
  );
}
