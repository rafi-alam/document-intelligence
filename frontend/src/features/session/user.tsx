"use client";

import { createContext, useContext } from "react";

import type { User } from "@/api/types";

export const UserContext = createContext<User | null>(null);

export function useUser(): User {
  const user = useContext(UserContext);
  if (!user) throw new Error("useUser needs AppFrame around it");
  return user;
}

/** A viewer can only look. The backend checks this too; here it only hides the buttons. */
export function useCanEdit(): boolean {
  return useUser().role === "editor";
}
