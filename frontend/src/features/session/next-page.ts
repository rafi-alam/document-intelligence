/**
 * Where to go after signing in. The address comes from the link, which a stranger may have made,
 * so only pages of this app are allowed.
 */
export function safeNextPage(next: string | null): string {
  if (!next) return "/";
  const here = "http://app.invalid";
  try {
    const url = new URL(next, here);
    const page = url.pathname + url.search;
    // A page that starts with two slashes would be read as the name of another site.
    const isOurs = next.startsWith("/") && url.origin === here && !page.startsWith("//");
    return isOurs ? page : "/";
  } catch {
    return "/";
  }
}
