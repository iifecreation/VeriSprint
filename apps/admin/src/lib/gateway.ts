/** R15: what we actually observed, not a "connected" claim. */
export function gatewayLine(name: string, configured: boolean, lastWebhookAt: string | null, failed24h: number): string {
  const parts = [`${name} ${configured ? "✓" : "✗"}`];
  parts.push(lastWebhookAt ? `last webhook ${new Date(lastWebhookAt).toLocaleString()}` : "no webhooks received");
  if (failed24h > 0) parts.push(`${failed24h} failed in 24h`);
  return parts.join(", ");
}
