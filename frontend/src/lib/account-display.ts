export function accountDisplay(value: { name?: unknown; email?: unknown; picture?: unknown } | undefined) {
  const name = textClaim(value?.name, 120);
  const email = textClaim(value?.email, 254);
  return {
    name,
    email: email && /^[^\s@]+@[^\s@]+$/.test(email) ? email : undefined,
    picture: googlePicture(value?.picture),
  };
}

export function accountNameClaims(value: Record<string, unknown> | undefined) {
  return {
    given_name: textClaim(value?.given_name, 80),
    family_name: textClaim(value?.family_name, 80),
  };
}

function textClaim(value: unknown, limit: number) {
  if (typeof value !== "string") return undefined;
  const text = value.trim();
  return text && text.length <= limit && Array.from(text).every((character) => {
    const code = character.charCodeAt(0);
    return code >= 32 && code !== 127;
  }) ? text : undefined;
}

function googlePicture(value: unknown) {
  if (typeof value !== "string" || value.length > 512) return undefined;
  try {
    const url = new URL(value);
    if (url.protocol === "https:" && /^lh\d+\.googleusercontent\.com$/.test(url.hostname)
        && !url.username && !url.password && !url.port) return url.href;
  } catch {
    // An invalid picture URL leaves the initials visible.
  }
  return undefined;
}

export function accountInitials(name: string) {
  return name.trim().split(/\s+/u).slice(0, 2)
    .map((part) => Array.from(part)[0] ?? "").join("").toUpperCase();
}
