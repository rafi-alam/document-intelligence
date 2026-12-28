/** Address of the backend. It is built into the pages, so a change needs a new build. */
export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api/v1";

export const API_ORIGIN = new URL(API_URL).origin;
