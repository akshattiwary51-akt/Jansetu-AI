import type { Role } from "./types";

export const homeFor = (role: Role) =>
  ({ CITIZEN: "/citizen", OFFICER: "/officer", ADMIN: "/admin" })[role];
