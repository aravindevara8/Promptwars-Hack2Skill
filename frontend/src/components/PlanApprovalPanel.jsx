export default function PlanApprovalPanel({
  order,
  plansForOrder,
  onApprove,
  onReject,
  busy,
}) {
  const activePlan =
    plansForOrder.find((p) => p.status === "awaiting_approval" || p.status === "approved") ||
    plansForOrder[plansForOrder.length - 1] ||
    null;

  const rejectedPlans = plansForOrder.filter(
    (p) => p.status === "rejected" || p.status === "superseded"
  );

  return (
    <section className="panel" aria-labelledby="plan-panel-heading">
      <h2 id="plan-panel-heading">Plan Approval &amp; Trade-Off Analysis</h2>
      {!order ? (
        <p className="muted">Select an order to inspect its plan.</p>
      ) : (
        <div className="stack-gap">
          <div className="meta-line">
            <strong>Order {order.id}</strong>
            <span>Destination: {order.node}</span>
            <span>
              Items:{" "}
              {Object.entries(order.items || {})
                .map(([k, v]) => `${k}:${v}`)
                .join(", ")}
            </span>
          </div>

          {rejectedPlans.length > 0 && (
            <div className="alert-box alert-hazard" role="status">
              <strong>Safety Gate History:</strong>
              <ul className="compact-list">
                {rejectedPlans.map((rp) => (
                  <li key={rp.id}>
                    {rp.id} ({rp.status}): {rp.rejection_reason}
                  </li>
                ))}
              </ul>
            </div>
          )}

          {activePlan ? (
            <div className="stack-gap">
              <div className="why-panel">
                <h3>Why This Plan ({activePlan.id})</h3>
                <p>{activePlan.explanation}</p>
              </div>

              <div className="meta-line">
                <span>Suppliers: {activePlan.supplier_ids.join(", ")}</span>
                <span>Vehicle: {activePlan.vehicle_id}</span>
                <span>ETA: {activePlan.eta_minutes} min</span>
                <span>Status: {activePlan.status.replace("_", " ")}</span>
              </div>

              {activePlan.previous_route && activePlan.previous_route.length > 0 && (
                <div className="route-compare">
                  <div>
                    <strong>Before flood:</strong> {activePlan.previous_route.join(" -> ")}
                  </div>
                  <div>
                    <strong>After re-plan:</strong> {activePlan.route.join(" -> ")}
                  </div>
                </div>
              )}

              {(!activePlan.previous_route || activePlan.previous_route.length === 0) && (
                <div>
                  <strong>Safe Route:</strong> {activePlan.route.join(" -> ")}
                </div>
              )}

              {activePlan.status === "awaiting_approval" && (
                <div className="action-row">
                  <button
                    type="button"
                    className="btn-primary"
                    disabled={busy}
                    onClick={() => onApprove(activePlan.id)}
                  >
                    Approve &amp; Dispatch
                  </button>
                  <button
                    type="button"
                    className="btn-danger"
                    disabled={busy}
                    onClick={() => onReject(activePlan.id)}
                  >
                    Reject Plan
                  </button>
                </div>
              )}

              {activePlan.status === "approved" && (
                <div className="comms-box">
                  <h3>Dispatched Messages</h3>
                  <p>
                    <strong>Driver:</strong> {activePlan.driver_message}
                  </p>
                  <p>
                    <strong>Requester ({order.language.toUpperCase()}):</strong>{" "}
                    {activePlan.requester_message}
                  </p>
                </div>
              )}
            </div>
          ) : (
            <p className="hazard-text">
              No active safe plan available for {order.id} (status: {order.status}).
            </p>
          )}
        </div>
      )}
    </section>
  );
}
