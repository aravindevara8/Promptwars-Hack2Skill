import { useState } from "react";
import HomePage from "./pages/HomePage";
import PrivacyPage from "./pages/PrivacyPage";
import TermsPage from "./pages/TermsPage";

export default function App() {
  const [page, setPage] = useState("dashboard");

  return (
    <div className="app-shell">
      <header className="navbar" role="banner">
        <a href="#main-content" className="skip-link">
          Skip to main content
        </a>
        <div className="navbar-inner">
          <div className="brand-block">
            <h1>Flood Disaster Management</h1>
            <p className="subtitle">
              Autonomous emergency supply coordination. Example scenario modeled on historical
              Hyderabad Musi River flood data (vehicles, suppliers, and flood triggers are
              simulated).
            </p>
          </div>
          <nav className="top-nav" aria-label="Primary navigation">
            <button
              type="button"
              className={`nav-btn ${page === "dashboard" ? "active" : ""}`}
              aria-current={page === "dashboard" ? "page" : undefined}
              onClick={() => setPage("dashboard")}
            >
              Dashboard
            </button>
            <button
              type="button"
              className={`nav-btn ${page === "privacy" ? "active" : ""}`}
              aria-current={page === "privacy" ? "page" : undefined}
              onClick={() => setPage("privacy")}
            >
              Privacy Policy
            </button>
            <button
              type="button"
              className={`nav-btn ${page === "terms" ? "active" : ""}`}
              aria-current={page === "terms" ? "page" : undefined}
              onClick={() => setPage("terms")}
            >
              Terms
            </button>
          </nav>
        </div>
      </header>

      {page === "dashboard" && <HomePage />}
      {page === "privacy" && <PrivacyPage />}
      {page === "terms" && <TermsPage />}

      <footer className="site-footer">
        <p>
          Road network, hospitals, and shelters simplified by hand from OpenStreetMap. Weather and
          river discharge data from Open-Meteo APIs. Demo only, not for real emergencies.
        </p>
      </footer>
    </div>
  );
}
