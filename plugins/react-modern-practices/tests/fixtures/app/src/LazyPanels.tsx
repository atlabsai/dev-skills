import { lazy, Suspense } from 'react';

const PanelA = lazy(() => import('./HookFormField'));
const PanelB = lazy(() => import('./ReactFormField'));

export const LazyPanels = () => (
  <Suspense fallback={null}>
    <PanelA />
    <PanelB />
  </Suspense>
);
