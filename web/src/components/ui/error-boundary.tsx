"use client";

import { Component, type ErrorInfo, type ReactNode } from "react";
import { Button } from "./button";
import { EmptyState } from "./empty-state";

type ErrorBoundaryProps = {
  children: ReactNode;
  title?: string;
  description?: string;
  resetKey?: string | number | null;
};

type ErrorBoundaryState = {
  hasError: boolean;
};

export class DashboardErrorBoundary extends Component<ErrorBoundaryProps, ErrorBoundaryState> {
  state: ErrorBoundaryState = {
    hasError: false,
  };

  static getDerivedStateFromError() {
    return { hasError: true };
  }

  componentDidCatch(error: Error, errorInfo: ErrorInfo) {
    console.error("dashboard_error_boundary", error, errorInfo);
  }

  componentDidUpdate(prevProps: ErrorBoundaryProps) {
    if (prevProps.resetKey !== this.props.resetKey && this.state.hasError) {
      this.setState({ hasError: false });
    }
  }

  render() {
    if (!this.state.hasError) {
      return this.props.children;
    }

    return (
      <EmptyState
        title={this.props.title ?? "Section unavailable"}
        description={
          this.props.description
          ?? "This dashboard section hit an unexpected rendering problem. Try again to recover it without leaving the page."
        }
        tone="danger"
        actions={(
          <Button
            variant="secondary"
            onClick={() => {
              this.setState({ hasError: false });
            }}
          >
            Try again
          </Button>
        )}
      />
    );
  }
}
