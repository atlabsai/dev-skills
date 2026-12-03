import { ErrorBoundary } from './Boundary';

export const UsesBoundary = () => (
  <ErrorBoundary>
    <a href="https://example.com">home</a>
  </ErrorBoundary>
);
