import "server-only";

import { headers } from "next/headers";
import { cache } from "react";
import { getSessionReference, sendToAccountService } from "@/lib/auth";
import { isRecord } from "@/lib/profile-edit";

export type PersonalDetails = {
  first_name: string | null;
  surname: string | null;
  birthdate: string | null;
};

export type OwnAccountDetails = PersonalDetails & { registered_at: string; has_details: boolean };

export const getOwnAccountDetails = cache(async () => {
  const session = await getSessionReference(await headers());
  if (!session) return { status: 401 };
  const response = await sendToAccountService(session.config, "account/details", { session_id: session.sessionId });
  if (!response?.ok) return { status: response?.status ?? 503 };
  try {
    const data: unknown = await response.json();
    if (isRecord(data) && typeof data.has_details === "boolean" && typeof data.registered_at === "string"
        && Number.isFinite(Date.parse(data.registered_at))
        && nullableText(data.first_name) && nullableText(data.surname) && nullableText(data.birthdate)) {
      return { status: 200, data: {
        has_details: data.has_details, registered_at: data.registered_at,
        first_name: data.first_name, surname: data.surname, birthdate: data.birthdate,
      } };
    }
  } catch {
    // Treat an invalid service response as unavailable.
  }
  return { status: 503 };
});

function nullableText(value: unknown): value is string | null {
  return value === null || typeof value === "string";
}

export function validPersonalDetails(value: unknown): value is PersonalDetails {
  return isRecord(value) && Object.keys(value).length === 3
    && nullableText(value.first_name) && nullableText(value.surname) && nullableText(value.birthdate);
}

export function personalDisplayName(identity: { name?: string; given_name?: string; family_name?: string } | undefined,
  details?: OwnAccountDetails) {
  if (details?.has_details) return [details.first_name, details.surname].filter(Boolean).join(" ") || undefined;
  return identity?.name ?? ([identity?.given_name, identity?.family_name].filter(Boolean).join(" ") || undefined);
}
