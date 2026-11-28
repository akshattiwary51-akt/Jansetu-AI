import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { Link, Navigate, useLocation } from "react-router-dom";
import { z } from "zod";
import { Alert, Button, Card, Field, PageTitle } from "../components/ui";
import { api, errorMessage } from "../lib/api";
import { homeFor } from "../lib/routes";
import type { User } from "../lib/types";
import { useSession } from "../store/session";

const password = z.string().min(10, "Use at least 10 characters").max(128)
  .regex(/\p{L}/u, "Include a letter").regex(/\d/, "Include a number");
const email = z.email("Enter a valid email");

const loginSchema = z.object({ email, password: z.string().min(1, "Enter your password") });
const registerSchema = z.object({
  full_name: z.string().trim().min(2, "Enter your full name").max(120), email, password,
});

type AuthReply = { access_token: string; user: User };

function useAfterAuth() {
  const user = useSession((s) => s.user);
  const from = (useLocation().state as { from?: string } | null)?.from;
  if (!user) return null;
  const home = homeFor(user.role);
  return <Navigate to={from?.startsWith(home) ? from : home} replace />;
}

export function Login() {
  const redirect = useAfterAuth();
  const [error, setError] = useState("");
  const { register, handleSubmit, formState: { errors, isSubmitting } } =
    useForm<z.infer<typeof loginSchema>>({ resolver: zodResolver(loginSchema) });
  if (redirect) return redirect;
  const submit = handleSubmit(async (values) => {
    setError("");
    try {
      const { data } = await api.post<AuthReply>("/auth/login", values);
      useSession.getState().signIn(data.access_token, data.user);
    } catch (e) {
      setError(errorMessage(e));
    }
  });
  return (
    <div className="mx-auto max-w-md">
      <PageTitle title="Sign in">For citizens, officers and administrators.</PageTitle>
      <Card>
        <form onSubmit={submit} noValidate className="space-y-4">
          {error && <Alert>{error}</Alert>}
          <Field label="Email" type="email" autoComplete="email"
            error={errors.email?.message} {...register("email")} />
          <Field label="Password" type="password" autoComplete="current-password"
            error={errors.password?.message} {...register("password")} />
          <Button type="submit" disabled={isSubmitting} className="w-full">
            {isSubmitting ? "Signing in…" : "Sign in"}
          </Button>
          <p className="text-sm">
            <Link to="/recover" className="underline">Forgot password?</Link>
            {" · "}<Link to="/register" className="underline">Create citizen account</Link>
          </p>
        </form>
      </Card>
    </div>
  );
}

export function Register() {
  const redirect = useAfterAuth();
  const [error, setError] = useState("");
  const { register, handleSubmit, formState: { errors, isSubmitting } } =
    useForm<z.infer<typeof registerSchema>>({ resolver: zodResolver(registerSchema) });
  if (redirect) return redirect;
  const submit = handleSubmit(async (values) => {
    setError("");
    try {
      const { data } = await api.post<AuthReply>("/auth/register", values);
      useSession.getState().signIn(data.access_token, data.user);
    } catch (e) {
      setError(errorMessage(e));
    }
  });
  return (
    <div className="mx-auto max-w-md">
      <PageTitle title="Create citizen account">Use made-up details in this prototype.</PageTitle>
      <Card>
        <form onSubmit={submit} noValidate className="space-y-4">
          {error && <Alert>{error}</Alert>}
          <Field label="Full name" autoComplete="name"
            error={errors.full_name?.message} {...register("full_name")} />
          <Field label="Email" type="email" autoComplete="email"
            error={errors.email?.message} {...register("email")} />
          <Field label="Password" type="password" autoComplete="new-password"
            error={errors.password?.message} {...register("password")} />
          <Button type="submit" disabled={isSubmitting} className="w-full">
            {isSubmitting ? "Creating…" : "Create account"}
          </Button>
        </form>
      </Card>
    </div>
  );
}

export function Recover() {
  const [form, setForm] = useState({ email: "", token: "", password: "" });
  const [message, setMessage] = useState<{ tone: "error" | "success"; text: string }>();
  const set = (key: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) =>
    setForm({ ...form, [key]: e.target.value });

  async function send(path: string, body: object) {
    setMessage(undefined);
    try {
      const { data } = await api.post<{ message: string }>(path, body);
      setMessage({ tone: "success", text: data.message });
    } catch (e) {
      setMessage({ tone: "error", text: errorMessage(e) });
    }
  }

  return (
    <div className="mx-auto max-w-md space-y-4">
      <PageTitle title="Recover your account" />
      <Alert tone="info">
        Email delivery is a mock in this prototype. An administrator running it in development mode
        can read the reset code in the server log.
      </Alert>
      {message && <Alert tone={message.tone}>{message.text}</Alert>}
      <Card>
        <form className="space-y-3" onSubmit={(e) => {
          e.preventDefault(); void send("/auth/password/forgot", { email: form.email });
        }}>
          <Field label="Email" type="email" required value={form.email} onChange={set("email")} />
          <Button type="submit">Request reset code</Button>
        </form>
      </Card>
      <Card>
        <form className="space-y-3" onSubmit={(e) => {
          e.preventDefault();
          void send("/auth/password/reset", { token: form.token, password: form.password });
        }}>
          <Field label="Reset code" required value={form.token} onChange={set("token")} />
          <Field label="New password (10+ characters, letters and numbers)" type="password"
            autoComplete="new-password" required value={form.password} onChange={set("password")} />
          <Button type="submit">Set new password</Button>
        </form>
      </Card>
    </div>
  );
}
