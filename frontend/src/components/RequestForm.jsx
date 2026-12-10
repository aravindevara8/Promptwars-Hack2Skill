import { useState } from "react";

const EXAMPLES = [
  {
    label: "English example",
    text: "Urgent: 45 people with children stranded at Dilsukhnagar shelter, need water and blankets",
    node: "dilsukhnagar",
  },
  {
    label: "Hindi example",
    text: "मदद: चारमीनार शेल्टर में 30 लोगों के लिए पानी और खाना तुरंत चाहिए",
    node: "charminar",
  },
  {
    label: "Telugu example",
    text: "అత్యవసరం: మూసారాంబాగ్ లో 25 మంది పిల్లలకు మందులు మరియు నీరు కావాలి",
    node: "moosarambagh_south",
  },
];

export default function RequestForm({ nodes, maxChars, onSubmit, busy }) {
  const [message, setMessage] = useState("");
  const [selectedNode, setSelectedNode] = useState("");

  const shelterAndHospitalNodes = (nodes || []).filter(
    (n) => n.kind === "shelter" || n.kind === "hospital"
  );

  async function handleSubmit(event) {
    event.preventDefault();
    if (!message.trim()) return;
    await onSubmit(message.trim(), selectedNode || null);
    setMessage("");
    setSelectedNode("");
  }

  return (
    <section className="panel" aria-labelledby="request-form-heading">
      <h2 id="request-form-heading">New Relief Request</h2>
      <div className="example-row" role="group" aria-label="Sample multilingual requests">
        {EXAMPLES.map((ex) => (
          <button
            key={ex.label}
            type="button"
            className="btn-secondary"
            onClick={() => {
              setMessage(ex.text);
              setSelectedNode(ex.node);
            }}
          >
            {ex.label}
          </button>
        ))}
      </div>

      <form onSubmit={handleSubmit} className="stack-form">
        <div className="field">
          <label htmlFor="req-message">Request message (English, Hindi, or Telugu)</label>
          <textarea
            id="req-message"
            rows={3}
            maxLength={maxChars || 600}
            value={message}
            onChange={(e) => setMessage(e.target.value)}
            placeholder="Describe location, people count, and needed supplies..."
            required
          />
          <span className="hint">{message.length}/{maxChars || 600} characters</span>
        </div>

        <div className="field-inline">
          <div className="field grow">
            <label htmlFor="req-node">Location override (optional)</label>
            <select
              id="req-node"
              value={selectedNode}
              onChange={(e) => setSelectedNode(e.target.value)}
            >
              <option value="">Auto-detect from message</option>
              {shelterAndHospitalNodes.map((node) => (
                <option key={node.id} value={node.id}>
                  {node.name} ({node.zone})
                </option>
              ))}
            </select>
          </div>
          <button type="submit" className="btn-primary" disabled={busy || !message.trim()}>
            {busy ? "Planning..." : "Submit Request"}
          </button>
        </div>
      </form>
    </section>
  );
}
