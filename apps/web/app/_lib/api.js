"use client";

function normalizeApiBaseUrl(value) {
  if (!value) {
    return "";
  }

  return value.replace(/\/$/, "");
}

export const DEFAULT_API_BASE_URL = normalizeApiBaseUrl(
  process.env.NEXT_PUBLIC_API_BASE_URL,
);

export async function readApiPayload(response, fallbackMessage) {
  let payload = null;
  try {
    payload = await response.json();
  } catch {
    payload = null;
  }

  if (!response.ok) {
    throw new Error(payload?.detail ?? fallbackMessage);
  }

  return payload;
}

export async function apiRequest(
  path,
  {
    apiBaseUrl = DEFAULT_API_BASE_URL,
    method = "GET",
    body,
    cache = "no-store",
    headers,
  } = {},
) {
  const response = await fetch(`${apiBaseUrl}${path}`, {
    method,
    cache,
    headers: {
      "Content-Type": "application/json",
      ...headers,
    },
    body: body ? JSON.stringify(body) : undefined,
  });

  return readApiPayload(response, `Request failed for ${path}.`);
}
