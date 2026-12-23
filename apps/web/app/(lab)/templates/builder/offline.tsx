'use client';

import { Notice } from '@/components/lab/ui';
import { useFactory } from '@/lib/factory';

/** The previews draw with fonts and sounds from the service, and fall back silently without it. */
export function PreviewsOffline() {
  const { error } = useFactory<{ status: string }>('/health');
  return error ? (
    <Notice tone="danger">{error} Until then, previews can look or sound wrong.</Notice>
  ) : null;
}
