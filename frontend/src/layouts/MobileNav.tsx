import { Menu, Plus } from "lucide-react";
import { NavLink } from "react-router";
import { cn } from "@/lib/utils";
import { useUiStore } from "@/stores/ui";
import { PRIMARY_NAV } from "./navigation";

const linkCls = ({ isActive }: { isActive: boolean }) =>
  cn("focus-ring flex h-14 flex-col items-center justify-center gap-0.5 text-[11px] font-medium text-muted-foreground", isActive && "text-primary");

/** Bottom bar on phones and tablets: three destinations, Quick add in the middle, and More. */
export function MobileBottomNav({ onOpenMenu }: { onOpenMenu: () => void }) {
  const items = PRIMARY_NAV.filter((i) => i.mobile);
  const openQuickAdd = useUiStore((s) => s.openQuickAdd);
  const [home, myDay, calendar] = items;
  return (
    <nav aria-label="Primary" className="fixed inset-x-0 bottom-0 z-40 border-t bg-surface/95 pb-safe backdrop-blur lg:hidden">
      <ul className="mx-auto grid max-w-md grid-cols-5">
        {[home, myDay].map((item) =>
          item ? (
            <li key={item.to}>
              <NavLink to={item.to} end={item.to === "/"} className={linkCls}>
                <item.icon className="size-5" aria-hidden />
                {item.label}
              </NavLink>
            </li>
          ) : null,
        )}
        <li className="flex items-center justify-center">
          <button
            type="button"
            onClick={() => openQuickAdd()}
            aria-label="Quick add"
            className="focus-ring flex size-12 items-center justify-center rounded-full bg-primary text-primary-foreground shadow-pop active:scale-95"
          >
            <Plus className="size-6" aria-hidden />
          </button>
        </li>
        {calendar && (
          <li>
            <NavLink to={calendar.to} className={linkCls}>
              <calendar.icon className="size-5" aria-hidden />
              {calendar.label}
            </NavLink>
          </li>
        )}
        <li>
          <button type="button" onClick={onOpenMenu} className="focus-ring flex h-14 w-full flex-col items-center justify-center gap-0.5 text-[11px] font-medium text-muted-foreground">
            <Menu className="size-5" aria-hidden />
            More
          </button>
        </li>
      </ul>
    </nav>
  );
}
