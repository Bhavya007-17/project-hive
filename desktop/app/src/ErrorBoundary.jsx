// Catches a crash in any screen and says what to do, because the robots do not stop when the page does.
import { Component } from "react";

export class ErrorBoundary extends Component {
  constructor(props) {
    super(props);
    this.state = { error: null };
  }

  static getDerivedStateFromError(error) {
    return { error };
  }

  render() {
    const { error } = this.state;
    if (!error) return this.props.children;
    return (
      <main className="startup-error" role="alert">
        <h1>The app stopped working</h1>
        <p>{error.message}</p>
        <button onClick={() => window.location.reload()} type="button">
          Reload
        </button>
        <p>The robots go on. To stop them, press the physical stop, or reload and press STOP ALL.</p>
      </main>
    );
  }
}
