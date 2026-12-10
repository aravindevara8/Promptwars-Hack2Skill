import { Component } from "react";

export default class ErrorBoundary extends Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false };
  }

  static getDerivedStateFromError() {
    return { hasError: true };
  }

  render() {
    if (this.state.hasError) {
      return (
        <main className="panel alert-box alert-hazard" role="alert">
          <h2>Something went wrong rendering the dashboard</h2>
          <p>Reload the page or reset the view to continue.</p>
          <button
            type="button"
            className="btn-primary"
            onClick={() => this.setState({ hasError: false })}
          >
            Recover View
          </button>
        </main>
      );
    }
    return this.props.children;
  }
}
