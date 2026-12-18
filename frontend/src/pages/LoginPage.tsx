import { useState } from "react";
import { useNavigate, useLocation, Link } from "react-router-dom";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { useAuth } from "../lib/session";

const authSchema = z.object({
  fullName: z.string().optional(),
  email: z.string().email("Enter a valid email address."),
  password: z.string().min(8, "Password must be at least 8 characters."),
});

type AuthFormValues = z.infer<typeof authSchema>;

export function LoginPage() {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [serverError, setServerError] = useState<string | null>(null);
  const { login, register: registerUser } = useAuth();
  const navigate = useNavigate();
  const target = useLocation().state?.eventId;

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<AuthFormValues>({
    resolver: zodResolver(authSchema),
  });

  const onSubmit = async (values: AuthFormValues) => {
    setServerError(null);
    try {
      if (mode === "login") {
        await login(values.email, values.password);
      } else {
        const pwd = values.password;
        if (
          !/[A-Z]/.test(pwd) ||
          !/[a-z]/.test(pwd) ||
          !/\d/.test(pwd) ||
          !/[^A-Za-z0-9\s]/.test(pwd)
        ) {
          setServerError(
            "Password must include uppercase, lowercase, a digit, and a special character.",
          );
          return;
        }
        const trimmedName = values.fullName?.trim() || "";
        if (trimmedName.length < 2) {
          setServerError("Full name must be at least 2 characters.");
          return;
        }
        await registerUser(trimmedName, values.email, pwd);
      }
      navigate(target ? "/events/" + encodeURIComponent(target) : "/events");
    } catch (err) {
      setServerError(
        err instanceof Error ? err.message : "Authentication failed.",
      );
    }
  };

  if (import.meta.env.MODE === "offline")
    return (
      <div className="auth-scene min-h-screen loader">
        <div className="auth-card p-8 space-y-5 max-w-md">
          <h1 className="heading-3">Offline preview</h1>
          <p>
            Sign-in and account reservations require the EVENTRA server. You can
            try the 3D stadium and save demo tickets here.
          </p>
          <Link to="/events" className="cta">
            Browse demo events
          </Link>
        </div>
      </div>
    );
  return (
    <div className="auth-scene min-h-screen bg-[#0c0e0d] text-[#faf9f8] pt-28 pb-20 px-6 flex items-center justify-center">
      <div className="w-full max-w-md auth-card border border-white/10 bg-white/[0.02] p-8 space-y-6">
        <div className="space-y-2">
          <p className="caption-4 uppercase tracking-[0.2em] text-[#cbff45]">
            EVENTRA
          </p>
          <h1 className="heading-3">
            {mode === "login" ? "Sign in to EVENTRA" : "Create your account"}
          </h1>
          <p className="body-6 text-[#faf9f8]/60">
            {mode === "login"
              ? "Access your bookings and reserve seats."
              : "Register once to book and manage event tickets."}
          </p>
        </div>

        <form
          onSubmit={handleSubmit(onSubmit)}
          noValidate
          className="space-y-4"
        >
          {mode === "register" && (
            <div className="space-y-1">
              <label htmlFor="fullName" className="caption-3 text-[#faf9f8]/80">
                Full name
              </label>
              <input
                id="fullName"
                type="text"
                {...register("fullName")}
                className="w-full px-4 py-2.5 rounded-full bg-white/[0.04] border border-white/15 text-[#faf9f8] text-sm focus:outline-none focus-visible:ring-1 focus-visible:ring-[#cbff45]"
              />
            </div>
          )}

          <div className="space-y-1">
            <label htmlFor="email" className="caption-3 text-[#faf9f8]/80">
              Email
            </label>
            <input
              id="email"
              autoComplete="email"
              type="email"
              {...register("email")}
              className="w-full px-4 py-2.5 rounded-full bg-white/[0.04] border border-white/15 text-[#faf9f8] text-sm focus:outline-none focus-visible:ring-1 focus-visible:ring-[#cbff45]"
            />
            {errors.email && (
              <p className="caption-4 text-[#cbff45]">{errors.email.message}</p>
            )}
          </div>

          <div className="space-y-1">
            <label htmlFor="password" className="caption-3 text-[#faf9f8]/80">
              Password
            </label>
            <input
              id="password"
              autoComplete={
                mode === "login" ? "current-password" : "new-password"
              }
              type="password"
              {...register("password")}
              className="w-full px-4 py-2.5 rounded-full bg-white/[0.04] border border-white/15 text-[#faf9f8] text-sm focus:outline-none focus-visible:ring-1 focus-visible:ring-[#cbff45]"
            />
            {errors.password && (
              <p className="caption-4 text-[#cbff45]">
                {errors.password.message}
              </p>
            )}
          </div>

          {serverError && (
            <p
              role="alert"
              className="caption-2 text-[#cbff45] border border-[#cbff45]/30 px-4 py-2"
            >
              {serverError}
            </p>
          )}

          <button
            type="submit"
            disabled={isSubmitting}
            className="w-full py-2.5 rounded-full cta text-xs font-semibold disabled:opacity-40 active:scale-[0.98] transition-all"
          >
            {isSubmitting
              ? "Please wait..."
              : mode === "login"
                ? "Sign in"
                : "Create account"}
          </button>
        </form>

        <div className="pt-4 border-t border-white/10 text-center">
          <button
            type="button"
            onClick={() => {
              setMode((prev) => (prev === "login" ? "register" : "login"));
              setServerError(null);
            }}
            className="caption-3 text-[#faf9f8]/60 hover:text-[#cbff45] transition-colors"
          >
            {mode === "login"
              ? "Need an account? Create one"
              : "Already have an account? Sign in"}
          </button>
        </div>
      </div>
    </div>
  );
}
