import { Component, type ErrorInfo, type ReactNode } from "react";

interface Props {
  children: ReactNode;
  fallback?: (error: Error, reset: () => void) => ReactNode;
}

interface State {
  error: Error | null;
}

/**
 * Generic error boundary (§5.6).
 *
 * Keeps a single component crash from blanking the whole desktop app and
 * offers a recovery action instead of a white screen. Crashes are logged to
 * the console (wire to backend observability in production) rather than
 * silently swallowed.
 */
export class ErrorBoundary extends Component<Props, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    // Surface to the backend / observability rather than swallowing.
    console.error("[ErrorBoundary] UI crash:", error, info.componentStack);
  }

  reset = (): void => this.setState({ error: null });

  render(): ReactNode {
    const { error } = this.state;
    if (!error) return this.props.children;
    if (this.props.fallback) return this.props.fallback(error, this.reset);
    return (
      <div role="alert" className="error-boundary">
        <h2>出错了</h2>
        <p>{error.message}</p>
        <button onClick={this.reset}>重试</button>
      </div>
    );
  }
}

export default ErrorBoundary;
