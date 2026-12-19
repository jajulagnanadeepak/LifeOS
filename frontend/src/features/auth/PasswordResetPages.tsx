import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation } from "@tanstack/react-query";
import { CheckCircle2 } from "lucide-react";
import { useForm } from "react-hook-form";
import { Link, useSearchParams } from "react-router";
import { z } from "zod";
import { Button } from "@/components/ui/button";
import { FormField } from "@/components/ui/form-field";
import { Input } from "@/components/ui/input";
import { api, ApiError } from "@/services/api";
import { AuthLayout } from "./AuthLayout";
import { passwordRule } from "./schemas";

const requestSchema = z.object({ email: z.email("Enter a valid email address") });
const confirmSchema = z
  .object({ new_password: passwordRule, confirm: z.string() })
  .refine((v) => v.new_password === v.confirm, { path: ["confirm"], message: "Passwords do not match" });

const backToLogin = (
  <Link to="/login" className="focus-ring rounded font-medium text-primary hover:underline">
    Back to sign in
  </Link>
);

export function ForgotPasswordPage() {
  const req = useMutation({ mutationFn: (email: string) => api.post<{ message: string }>("/auth/password-reset/request", { email }, false) });
  const form = useForm<z.infer<typeof requestSchema>>({ resolver: zodResolver(requestSchema), defaultValues: { email: "" } });

  return (
    <AuthLayout title="Reset your password" subtitle="Enter your account email and we'll send a reset link." footer={backToLogin}>
      {req.isSuccess ? (
        <div role="status" className="grid gap-2 rounded-xl border bg-surface p-4 text-sm">
          <p className="flex items-center gap-2 font-medium">
            <CheckCircle2 className="size-4 text-success" /> Check your inbox
          </p>
          <p className="text-muted-foreground">{req.data.message}</p>
          <p className="text-caption text-muted-foreground">
            Email delivery is not configured in this development build; the reset link is written to the API server log.
          </p>
        </div>
      ) : (
        <form onSubmit={form.handleSubmit((v) => req.mutate(v.email))} noValidate className="grid gap-4">
          <FormField label="Email" error={form.formState.errors.email?.message}>
            <Input type="email" autoComplete="email" autoFocus {...form.register("email")} />
          </FormField>
          {req.isError && <p role="alert" className="text-sm text-destructive">{req.error.message}</p>}
          <Button type="submit" size="lg" loading={req.isPending}>
            Send reset link
          </Button>
        </form>
      )}
    </AuthLayout>
  );
}

export function ResetPasswordPage() {
  const [params] = useSearchParams();
  const token = params.get("token") ?? "";
  const confirm = useMutation({
    mutationFn: (new_password: string) => api.post<{ message: string }>("/auth/password-reset/confirm", { token, new_password }, false),
  });
  const form = useForm<z.infer<typeof confirmSchema>>({ resolver: zodResolver(confirmSchema), defaultValues: { new_password: "", confirm: "" } });
  const { errors } = form.formState;

  if (!token) {
    return (
      <AuthLayout title="Invalid reset link" subtitle="This link is missing its token. Request a new one." footer={backToLogin}>
        <Button asChild size="lg">
          <Link to="/forgot-password">Request a new link</Link>
        </Button>
      </AuthLayout>
    );
  }

  return (
    <AuthLayout title="Choose a new password" subtitle="Other devices will be signed out." footer={backToLogin}>
      {confirm.isSuccess ? (
        <div role="status" className="grid gap-4">
          <p className="flex items-center gap-2 text-sm font-medium">
            <CheckCircle2 className="size-4 text-success" /> {confirm.data.message}
          </p>
          <Button asChild size="lg">
            <Link to="/login">Sign in</Link>
          </Button>
        </div>
      ) : (
        <form onSubmit={form.handleSubmit((v) => confirm.mutate(v.new_password))} noValidate className="grid gap-4">
          <FormField label="New password" error={errors.new_password?.message}>
            <Input type="password" autoComplete="new-password" autoFocus {...form.register("new_password")} />
          </FormField>
          <FormField label="Confirm password" error={errors.confirm?.message}>
            <Input type="password" autoComplete="new-password" {...form.register("confirm")} />
          </FormField>
          {confirm.isError && (
            <p role="alert" className="text-sm text-destructive">
              {confirm.error instanceof ApiError ? confirm.error.message : "Something went wrong"}
            </p>
          )}
          <Button type="submit" size="lg" loading={confirm.isPending}>
            Update password
          </Button>
        </form>
      )}
    </AuthLayout>
  );
}
