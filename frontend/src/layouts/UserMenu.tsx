import { LogOut, Settings, Shield, User } from "lucide-react";
import { useNavigate } from "react-router";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { useLogout } from "@/features/auth/api";
import { useAuthStore } from "@/stores/auth";
import { initials } from "@/utils/format";

export function UserMenu() {
  const user = useAuthStore((s) => s.user);
  const logout = useLogout();
  const navigate = useNavigate();
  if (!user) return null;
  return (
    <DropdownMenu>
      <DropdownMenuTrigger
        className="focus-ring flex size-9 items-center justify-center rounded-full bg-accent text-[13px] font-semibold text-accent-foreground ring-1 ring-border transition-opacity hover:opacity-90"
        aria-label="Open profile menu"
      >
        {initials(user.full_name)}
      </DropdownMenuTrigger>
      <DropdownMenuContent className="w-60">
        <DropdownMenuLabel className="grid gap-0.5 text-foreground">
          <span className="truncate text-sm font-medium">{user.full_name}</span>
          <span className="truncate text-caption font-normal text-muted-foreground">{user.email}</span>
        </DropdownMenuLabel>
        <DropdownMenuSeparator />
        <DropdownMenuItem onSelect={() => void navigate("/settings?tab=profile")}>
          <User /> Profile
        </DropdownMenuItem>
        <DropdownMenuItem onSelect={() => void navigate("/settings?tab=security")}>
          <Shield /> Security
        </DropdownMenuItem>
        <DropdownMenuItem onSelect={() => void navigate("/settings")}>
          <Settings /> Settings
        </DropdownMenuItem>
        <DropdownMenuSeparator />
        <DropdownMenuItem onSelect={() => logout.mutate()} destructive>
          <LogOut /> Sign out
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
