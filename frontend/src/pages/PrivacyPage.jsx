export default function PrivacyPage() {
  return (
    <main id="main-content" className="panel legal-page" tabIndex={-1} aria-labelledby="privacy-heading">
      <h2 id="privacy-heading">Privacy Policy</h2>
      <p>
        ReRoute is an educational emergency relief coordination demonstration built for the
        PromptWars hackathon.
      </p>
      <h3>What Information Is Collected</h3>
      <ul>
        <li>
          <strong>Request message text:</strong> The emergency plea text you type or select from
          the example buttons.
        </li>
        <li>
          <strong>Selected location node:</strong> The Hyderabad Musi shelter or hospital node
          detected from your request or chosen in the form.
        </li>
      </ul>
      <h3>How Data Is Processed and Stored</h3>
      <ul>
        <li>
          When AI mode is enabled, request text and structured planning context are sent to Google
          Gemini via Vertex AI to extract order details, explain trade-offs, and draft dispatch
          messages.
        </li>
        <li>
          Submitted orders, generated plans, simulated hazards, and agent logs are stored in
          Google Cloud Firestore (or in-memory during local runs) for active demonstration state.
        </li>
      </ul>
      <h3>Retention and Contact</h3>
      <p>
        Demo records are retained only for the active evaluation window and can be cleared using the
        Reset Demo control. Do not enter real personal or medical information. For inquiries, contact
        Aravind at aravind.niat.demo@example.com.
      </p>
    </main>
  );
}
