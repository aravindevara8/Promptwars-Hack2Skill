export default function TermsPage() {
  return (
    <main id="main-content" className="panel legal-page" tabIndex={-1} aria-labelledby="terms-heading">
      <h2 id="terms-heading">Terms and Conditions</h2>
      <ul>
        <li>
          <strong>Demonstration only:</strong> ReRoute is a software prototype created for
          academic and hackathon evaluation.
        </li>
        <li>
          <strong>Simulated data:</strong> All flood zones, vehicles, supplier inventories, and
          relief requests are simulated. Road geometry is simplified from OpenStreetMap.
        </li>
        <li>
          <strong>Not for real emergencies:</strong> Do not use this application for real-world
          disaster response, medical dispatch, or life-safety decisions. Contact local emergency
          services in a real emergency.
        </li>
        <li>
          <strong>No warranty:</strong> This service is provided as-is without warranties of
          availability, routing accuracy, or fitness for any operational purpose.
        </li>
      </ul>
    </main>
  );
}
