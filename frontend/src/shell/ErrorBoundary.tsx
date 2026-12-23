import { Component, type ReactNode } from "react";

interface ErrorBoundaryProps {
  children: ReactNode;
}

/**
 * Shows a plain message in place of children that fail to render, so one page's odd data can't
 * blank the whole app. The link loads the page again from the server.
 */
export default class ErrorBoundary extends Component<ErrorBoundaryProps, { failed: boolean }> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  render() {
    if (!this.state.failed) {
      return this.props.children;
    }
    return (
      <div className="card" role="alert">
        <h1>Something went wrong</h1>
        <p>This page couldn't be shown.</p>
        <a className="reload-link" href={window.location.href}>
          Reload the page
        </a>
      </div>
    );
  }
}
