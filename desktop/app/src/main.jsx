// Starts the app: theme first, then the shared worker, then the screens.
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "./styles.css";
import App from "./App.jsx";
import { ErrorBoundary } from "./ErrorBoundary.jsx";
import { NoSharedWorker, startClient } from "./api/client.js";
import { applyTheme } from "./ui/theme.js";

applyTheme();

const root = createRoot(document.getElementById("root"));

function render() {
  root.render(
    <StrictMode>
      <ErrorBoundary>
        <App />
      </ErrorBoundary>
    </StrictMode>,
  );
}

try {
  startClient();
  render();
} catch (error) {
  if (!(error instanceof NoSharedWorker)) throw error;
  root.render(
    <main className="startup-error">
      <h1>Hive cannot run here</h1>
      <p>This browser cannot run the Hive app. It has no SharedWorker, and STOP ALL needs one. Use Chrome or Edge on a computer.</p>
    </main>,
  );
}
