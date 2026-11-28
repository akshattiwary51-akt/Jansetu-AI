import { create } from "zustand";
import type { User } from "../lib/types";

interface Session {
  token: string | null;
  user: User | null;
  ready: boolean;
  signIn: (token: string, user: User) => void;
  setUser: (user: User) => void;
  clear: () => void;
}

// The access token lives only in memory. The refresh token is an httpOnly cookie.
export const useSession = create<Session>((set) => ({
  token: null,
  user: null,
  ready: false,
  signIn: (token, user) => set({ token, user, ready: true }),
  setUser: (user) => set({ user }),
  clear: () => set({ token: null, user: null, ready: true }),
}));
