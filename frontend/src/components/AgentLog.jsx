export default function AgentLog({ events }) {
  return (
    <section className="panel" aria-labelledby="agent-log-heading">
      <h2 id="agent-log-heading">Agent Activity Log ({events.length})</h2>
      <ul className="log-list">
        {events.slice(0, 25).map((evt, index) => (
          <li key={`${evt.time}-${index}`} className={evt.action === "rejected" ? "hazard-text" : ""}>
            <span className="log-agent">[{evt.agent}]</span>{" "}
            <span className="log-action">{evt.action}:</span> {evt.detail}
          </li>
        ))}
      </ul>
    </section>
  );
}
