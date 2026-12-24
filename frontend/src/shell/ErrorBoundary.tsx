import { Component, type ReactNode } from "react";

interface ErrorBoundaryProps {
  children: ReactNode;
  /** A failed boundary tries its children again when this changes. */
  resetKey?: unknown;
  /** Shown in place of the message, for a part too small to hold it. */
  fallback?: ReactNode;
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

  componentDidUpdate(previous: ErrorBoundaryProps) {
    // Only on a change: an update with the same key is the failure itself being shown.
    if (this.state.failed && previous.resetKey !== this.props.resetKey) {
      this.setState({ failed: false });
    }
  }

  render() {
    if (!this.state.failed) {
      return this.props.children;
    }
    if (this.props.fallback !== undefined) {
      return this.props.fallback;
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
