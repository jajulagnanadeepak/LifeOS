import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import { Link, useLocation, useNavigate } from "react-router";
import { Button } from "@/components/ui/button";
import { FormField } from "@/components/ui/form-field";
import { Input } from "@/components/ui/input";
import { ApiError } from "@/services/api";
import { useLogin } from "./api";
import { AuthLayout } from "./AuthLayout";
import { loginSchema, type LoginValues } from "./schemas";

export function LoginPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const login = useLogin();
  const form = useForm<LoginValues>({ resolver: zodResolver(loginSchema), defaultValues: { email: "", password: "" } });
  const { errors } = form.formState;
  const from = (location.state as { from?: string } | null)?.from ?? "/";

  const onSubmit = form.handleSubmit(async (values) => {
    try {
      await login.mutateAsync(values);
      void navigate(from, { replace: true });
    } catch (e) {
      form.setError("root", { message: e instanceof ApiError ? e.message : "Could not sign in. Try again." });
    }
  });

  return (
    <AuthLayout
      title="Welcome back"
      subtitle="Sign in to your LifeOS workspace."
      footer={
        <>
          New to LifeOS?{" "}
          <Link to="/register" className="focus-ring rounded font-medium text-primary hover:underline">
            Create an account
          </Link>
        </>
      }
    >
      <form onSubmit={onSubmit} noValidate className="grid gap-4" aria-label="Sign in">
        <FormField label="Email" error={errors.email?.message}>
          <Input type="email" autoComplete="email" autoFocus {...form.register("email")} />
        </FormField>
        <FormField label="Password" error={errors.password?.message}>
          <Input type="password" autoComplete="current-password" {...form.register("password")} />
        </FormField>
        <div className="-mt-1 flex justify-end">
          <Link to="/forgot-password" className="focus-ring rounded text-caption text-muted-foreground hover:text-foreground">
            Forgot password?
          </Link>
        </div>
        {errors.root && (
          <p role="alert" className="rounded-md bg-destructive/10 px-3 py-2 text-sm text-destructive">
            {errors.root.message}
          </p>
        )}
        <Button type="submit" size="lg" loading={login.isPending}>
          Sign in
        </Button>
      </form>
    </AuthLayout>
  );
}
