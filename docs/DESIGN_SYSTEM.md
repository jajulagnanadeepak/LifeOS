# Design system

Tokens live in `frontend/src/styles/globals.css` as CSS variables and are mapped into Tailwind v4 with `@theme inline`. Components never use raw colours: they use semantic tokens, so light and dark themes come from swapping variables under `.dark`.

## Colour tokens
| Token | Use |
| --- | --- |
| `background` | App canvas (soft neutral / near-black) |
| `surface`, `surface-2` | Cards, popovers / sidebar and subtle panels |
| `foreground`, `muted-foreground` | Primary / secondary text |
| `muted` | Hover backgrounds, skeletons, tab rails |
| `border`, `input`, `ring` | Dividers / field borders / focus ring |
| `primary`, `primary-foreground` | Main actions, active nav icon (restrained indigo) |
| `accent`, `accent-foreground` | Soft highlighted surfaces (stat icons, subtle buttons) |
| `success`, `warning`, `destructive` | Status and destructive actions |
| `chart-1…5` | Data series |

Colours are OKLCH. Text tokens meet WCAG AA against their surfaces in both themes.

## Theme
`light`, `dark`, `system` stored in `localStorage` (`lifeos-theme`) and on the account (`user_preferences.theme`). An inline script in `index.html` applies the class before first paint (no flash). `system` follows `prefers-color-scheme` live.

## Typography
Inter Variable (self-hosted via `@fontsource-variable/inter`).
| Role | Class | Size |
| --- | --- | --- |
| Display (page titles) | `text-display font-semibold` | 28/36, −0.022em |
| Title (dialogs) | `text-title font-semibold` | 18/26 |
| Card title | `text-[15px] font-semibold` | 15 |
| Body | `text-sm` | 14/20 |
| Label | `Label` component | 13, medium |
| Caption | `text-caption` | 12/16 |

## Shape, depth, motion
- Radius: `--radius` 12px → `rounded-md` (10px) controls, `rounded-lg` (12px), `rounded-xl` (16px) cards and dialogs.
- Shadows: `shadow-card` (hairline) for cards; `shadow-pop` for menus, dialogs, toasts.
- Motion: 150–220 ms ease-out enters (`animate-enter`, drawer slides). `prefers-reduced-motion` disables animation.

## Components (`src/components/ui`)
Button (primary, secondary, ghost, subtle, destructive, link; sm/md/lg/icon; `loading`), Input, Textarea, Label, FormField (label + hint + error wired with `aria-describedby` / `aria-invalid`), Select (Radix) and NativeSelect (long lists), Dialog, Sheet (drawer: left/right/bottom), Card family, Badge, Tooltip, DropdownMenu (items, checkbox, radio), Tabs, Table, Skeleton / ListSkeleton, EmptyState, Switch, Checkbox, ConfirmDialog (Radix AlertDialog), PageHeader + Breadcrumbs, Kbd, Spinner, Toaster (sonner).

States: every interactive component has hover, `focus-visible` ring (`focus-ring` utility), disabled (`opacity-50`, `not-allowed`), loading (`Button loading` shows a spinner and sets `aria-busy`) and error (`aria-invalid` → destructive border) styles.

## Layout
- ≥1024px: fixed 248px sidebar, sticky top bar (search, Quick add, notifications, theme, profile), content max 72rem.
- <1024px: sidebar becomes a left drawer (“More”), compact bottom nav for Home, My Day, My Vault, Finance; respects safe-area insets; checked for no horizontal overflow at 390px and 820px.

## Accessibility
Semantic landmarks (`nav`, `main`, `header`), skip link, labelled icon buttons, Radix primitives for focus management and keyboard support, visible focus rings, live `role="alert"` on form errors, chart has a text alternative.
