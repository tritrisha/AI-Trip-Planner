export async function api(path, method = 'GET', body) {
  let response;
  try {
    response = await fetch('/api/tripwise' + path, {
      method,
      cache: 'no-store',
      ...(body === undefined ? {} : {
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      }),
    });
  } catch {
    throw new Error('TripWise could not reach the backend.');
  }
  if (response.status === 204) return null;
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = typeof payload.detail === 'string' ? payload.detail : payload.detail?.[0]?.msg;
    const error = new Error(detail || 'TripWise could not complete this request.');
    error.status = response.status;
    throw error;
  }
  return payload;
}
