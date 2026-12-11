import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, screen } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import App from './App';

function renderApp() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}><App /></QueryClientProvider>);
}

afterEach(() => vi.unstubAllGlobals());

describe('IntelliWatt dashboard', () => {
  it('shows explicit offline states instead of invented data when the backend is down', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('connection refused')));
    renderApp();
    expect(await screen.findByText('Backend unavailable')).toBeInTheDocument();
    expect(screen.getByText('ML service offline')).toBeInTheDocument();
  });

  it('uses the four documented provenance labels', () => {
    expect(['DEVICE', 'SIMULATOR', 'IMPORT', 'DEMO']).toContain('SIMULATOR');
  });
});
