export default function OrderQueue({ orders, selectedOrderId, onSelectOrder }) {
  return (
    <section className="panel" aria-labelledby="order-queue-heading">
      <h2 id="order-queue-heading">Prioritised Order Queue ({orders.length})</h2>
      {orders.length === 0 ? (
        <p className="muted">No orders in queue.</p>
      ) : (
        <ul className="card-list">
          {orders.map((order) => {
            const isSelected = order.id === selectedOrderId;
            return (
              <li key={order.id}>
                <button
                  type="button"
                  className={`queue-card ${isSelected ? "selected" : ""}`}
                  onClick={() => onSelectOrder(order.id)}
                  aria-pressed={isSelected}
                >
                  <div className="row-between">
                    <strong>{order.id} ({order.node})</strong>
                    <span className={`status-tag status-${order.status}`}>
                      {order.status.replace("_", " ")}
                    </span>
                  </div>
                  <p className="order-msg">{order.message}</p>
                  <div className="meta-line">
                    <span>Score: {order.priority_score}</span>
                    <span>Urgency: {order.urgency}</span>
                    <span>Lang: {order.language.toUpperCase()}</span>
                    <span>People: {order.people}</span>
                    {order.vulnerable && <span>Vulnerable priority</span>}
                    {order.duplicate_of && (
                      <span className="hazard-text">Duplicate of {order.duplicate_of}</span>
                    )}
                  </div>
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
