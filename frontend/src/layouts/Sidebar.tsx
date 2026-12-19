import { NavLink } from "react-router";
import { Logo } from "@/components/Logo";
import { cn } from "@/lib/utils";
import { NAV_SECTIONS, SECONDARY_NAV, type NavItem } from "./navigation";

function NavRow({ item, onNavigate }: { item: NavItem; onNavigate?: () => void }) {
  return (
    <li>
      <NavLink
        to={item.to}
        end={item.to === "/"}
        onClick={onNavigate}
        className={({ isActive }) =>
          cn(
            "focus-ring group flex h-9 items-center gap-3 rounded-md px-2.5 text-[13.5px] font-medium text-muted-foreground transition-colors hover:bg-muted hover:text-foreground",
            isActive && "bg-surface text-foreground shadow-card ring-1 ring-border hover:bg-surface",
          )
        }
      >
        {({ isActive }) => (
          <>
            <item.icon className={cn("size-[18px] shrink-0", isActive && "text-primary")} aria-hidden />
            <span className="flex-1 truncate">{item.label}</span>
          </>
        )}
      </NavLink>
    </li>
  );
}

export function SidebarNav({ onNavigate }: { onNavigate?: () => void }) {
  return (
    <div className="flex h-full flex-col gap-5 px-3 py-4">
      <div className="px-2.5 pt-1">
        <Logo />
      </div>
      <nav aria-label="Main" className="flex flex-1 flex-col justify-between gap-6 overflow-y-auto">
        <div className="grid gap-4">
          {NAV_SECTIONS.map((section, i) => (
            <div key={section.label ?? i} className="grid gap-1">
              {section.label && <p className="px-2.5 text-[11px] font-medium tracking-wide text-muted-foreground/80 uppercase">{section.label}</p>}
              <ul className="grid gap-0.5">
                {section.items.map((item) => (
                  <NavRow key={item.to} item={item} onNavigate={onNavigate} />
                ))}
              </ul>
            </div>
          ))}
        </div>
        <ul className="grid gap-0.5">
          {SECONDARY_NAV.map((item) => (
            <NavRow key={item.to} item={item} onNavigate={onNavigate} />
          ))}
        </ul>
      </nav>
    </div>
  );
}
