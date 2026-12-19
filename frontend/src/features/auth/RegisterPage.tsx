import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import { Link, useNavigate } from "react-router";
import { Button } from "@/components/ui/button";
import { FormField } from "@/components/ui/form-field";
import { Input } from "@/components/ui/input";
import { ApiError } from "@/services/api";
import { browserTimezone } from "@/utils/format";
import { useRegister } from "./api";
import { AuthLayout } from "./AuthLayout";
import { registerSchema, type RegisterValues } from "./schemas";

export function RegisterPage() {
  const navigate = useNavigate();
  const register = useRegister();
  const form = useForm<RegisterValues>({
    resolver: zodResolver(registerSchema),
    defaultValues: { full_name: "", email: "", password: "" },
  });
  const { errors } = form.formState;

  const onSubmit = form.handleSubmit(async (values) => {
    try {
      await register.mutateAsync({ ...values, timezone: browserTimezone() });
      void navigate("/", { replace: true });
    } catch (e) {
      if (e instanceof ApiError) {
        for (const [field, msg] of Object.entries(e.fieldErrors)) {
          if (field in values) form.setError(field as keyof RegisterValues, { message: msg });
        }
        form.setError("root", { message: e.message });
      } else {
        form.setError("root", { message: "Could not create your account. Try again." });
      }
    }
  });

  return (
    <AuthLayout
      title="Create your workspace"
      subtitle="It takes less than a minute. No credit card, no setup."
      footer={
        <>
          Already have an account?{" "}
          <Link to="/login" className="focus-ring rounded font-medium text-primary hover:underline">
            Sign in
          </Link>
        </>
      }
    >
      <form onSubmit={onSubmit} noValidate className="grid gap-4" aria-label="Create account">
        <FormField label="Full name" error={errors.full_name?.message}>
          <Input autoComplete="name" autoFocus {...form.register("full_name")} />
        </FormField>
        <FormField label="Email" error={errors.email?.message}>
          <Input type="email" autoComplete="email" {...form.register("email")} />
        </FormField>
        <FormField label="Password" error={errors.password?.message} hint="At least 8 characters, with a letter and a number.">
          <Input type="password" autoComplete="new-password" {...form.register("password")} />
        </FormField>
        {errors.root && (
          <p role="alert" className="rounded-md bg-destructive/10 px-3 py-2 text-sm text-destructive">
            {errors.root.message}
          </p>
        )}
        <Button type="submit" size="lg" loading={register.isPending}>
          Create account
        </Button>
      </form>
    </AuthLayout>
  );
}
