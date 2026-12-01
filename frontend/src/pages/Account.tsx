import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { Alert, Button, Card, Field, PageTitle } from "../components/ui";
import { api, errorMessage, signOut } from "../lib/api";

export default function Account() {
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const change = useMutation({
    mutationFn: () => api.post("/me/password", { current_password: current, password: next }),
    // The server has already ended every session; clear this one too.
    onSuccess: () => signOut().catch(() => undefined),
  });
  return (
    <>
      <PageTitle title="Account">Changing your password signs you out everywhere.</PageTitle>
      <Card className="max-w-md">
        <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); change.mutate(); }}>
          <Field label="Current password" type="password" autoComplete="current-password" required
            value={current} onChange={(e) => setCurrent(e.target.value)} />
          <Field label="New password (10+ characters, letters and numbers)" type="password"
            autoComplete="new-password" required minLength={10} value={next}
            onChange={(e) => setNext(e.target.value)} />
          <Button type="submit" disabled={change.isPending}>Change password</Button>
          {change.isError && <Alert>{errorMessage(change.error)}</Alert>}
        </form>
      </Card>
    </>
  );
}
