// Developer-only: open the app with ?sim=ws://localhost:8313 to connect to the pretend box in firmware/sim.
// Only this computer is allowed, so a link can never point the app at somebody else's server.
export function simUrl(search: string): string | null {
  const value = new URLSearchParams(search).get('sim');
  if (!value) return null;
  return /^ws:\/\/(localhost|127\.0\.0\.1):\d{2,5}\/?$/.test(value) ? value : null;
}
