import type { DateSelectArg, EventClickArg, EventInput, EventSourceFuncArg } from "@fullcalendar/core";
import dayGridPlugin from "@fullcalendar/daygrid";
import interactionPlugin from "@fullcalendar/interaction";
import listPlugin from "@fullcalendar/list";
import luxonPlugin from "@fullcalendar/luxon3";
import FullCalendar from "@fullcalendar/react";
import timeGridPlugin from "@fullcalendar/timegrid";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { CalendarDays, ChevronLeft, ChevronRight, MapPin, Plus, Repeat } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useNavigate, useSearchParams } from "react-router";
import { Segmented } from "@/components/common/States";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { PageHeader } from "@/components/ui/page-header";
import { ListSkeleton } from "@/components/ui/skeleton";
import { Switch } from "@/components/ui/switch";
import { usePreferences } from "@/features/settings/api";
import { useIsDesktop } from "@/hooks/use-media-query";
import { api } from "@/services/api";
import type { CalendarEvent, CalendarItem, Preferences } from "@/types/api";
import { formatInZone } from "@/utils/format";
import { EventDialog, type EventDraftSeed } from "./EventDialog";

type View = "timeGridDay" | "timeGridWeek" | "dayGridMonth" | "listWeek";
const VIEWS: { value: View; label: string }[] = [
  { value: "timeGridDay", label: "Day" },
  { value: "timeGridWeek", label: "Week" },
  { value: "dayGridMonth", label: "Month" },
  { value: "listWeek", label: "Agenda" },
];

function addDay(isoDate: string): string {
  const d = new Date(`${isoDate}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + 1);
  return d.toISOString().slice(0, 10);
}

function toInput(item: CalendarItem): EventInput {
  return {
    id: item.id,
    title: item.title,
    start: item.start,
    end: item.all_day ? addDay(item.end) : item.end, // FullCalendar all-day ends are exclusive
    allDay: item.all_day,
    classNames: [item.type === "task" ? "task-item" : "event-item", item.completed ? "task-done" : ""],
    extendedProps: item,
  };
}

function Upcoming({ prefs, onOpen }: { prefs: Preferences; onOpen: (item: CalendarItem) => void }) {
  const upcoming = useQuery({ queryKey: ["calendar", "upcoming"], queryFn: () => api.get<CalendarItem[]>("/events/upcoming", { days: 14, limit: 8 }) });
  return (
    <Card>
      <CardHeader><CardTitle>Next 14 days</CardTitle></CardHeader>
      <CardContent>
        {upcoming.isLoading ? (
          <ListSkeleton />
        ) : !upcoming.data?.length ? (
          <EmptyState compact icon={CalendarDays} title="Nothing scheduled" description="Select a time on the calendar to add an event." />
        ) : (
          <ul className="grid gap-1">
            {upcoming.data.map((e) => (
              <li key={e.id}>
                <button type="button" onClick={() => onOpen(e)} className="focus-ring -mx-2 grid w-[calc(100%+1rem)] gap-0.5 rounded-lg px-2 py-1.5 text-left hover:bg-muted/60">
                  <span className="flex items-center gap-1.5 truncate text-sm font-medium">
                    {e.title} {e.is_recurring && <Repeat className="size-3 text-muted-foreground" aria-label="Repeats" />}
                  </span>
                  <span className="text-caption text-muted-foreground">
                    {e.all_day ? `${e.start} · all day` : formatInZone(e.start, prefs)}
                    {e.location && <><MapPin className="ml-1.5 inline size-3" aria-hidden /> {e.location}</>}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}

export function CalendarPage() {
  const prefs = usePreferences();
  const isDesktop = useIsDesktop();
  const calRef = useRef<FullCalendar>(null);
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const [view, setView] = useState<View>(isDesktop ? "timeGridWeek" : "listWeek");
  const [title, setTitle] = useState("");
  const [showTasks, setShowTasks] = useState(true);
  const [seed, setSeed] = useState<EventDraftSeed | null>(null);
  const [editing, setEditing] = useState<{ event: CalendarEvent; occurrence: string | null } | null>(null);

  const apiCal = () => calRef.current?.getApi();
  const refetch = () => {
    apiCal()?.refetchEvents();
    void qc.invalidateQueries({ queryKey: ["calendar"] });
  };

  const openEvent = async (id: string, occurrence: string | null) => {
    try {
      const ev = await api.get<CalendarEvent>(`/events/${id}`);
      setEditing({ event: ev, occurrence });
    } catch {
      /* deleted meanwhile */
    }
  };

  const openItem = (item: CalendarItem) => {
    if (item.type === "task") void navigate(`/my-day?task=${item.source_id}`);
    else void openEvent(item.source_id, item.occurrence_date);
  };

  useEffect(() => {
    const date = params.get("date");
    if (date) apiCal()?.gotoDate(date);
    const ev = params.get("event");
    // oxlint-disable-next-line react/set-state-in-effect -- opens the dialog after fetching the linked event
    if (ev) void openEvent(ev, null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    apiCal()?.refetchEvents();
  }, [showTasks]);

  const fetchEvents = (info: EventSourceFuncArg, success: (e: EventInput[]) => void, failure: (e: Error) => void) => {
    api
      .get<CalendarItem[]>("/events", { start: info.startStr, end: info.endStr, include_tasks: showTasks })
      .then((items) => success(items.map(toInput)))
      .catch(failure);
  };

  return (
    <>
      <PageHeader
        title="Calendar"
        description="Events, repeating routines and task deadlines in one place."
        actions={<Button onClick={() => setSeed({ start: "" })}><Plus /> New event</Button>}
      />
      {!prefs.data ? (
        <ListSkeleton rows={8} />
      ) : (
        <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_18rem]">
          <Card className="min-w-0">
            <CardContent className="grid gap-3 pt-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-1">
                  <Button variant="secondary" size="icon-sm" aria-label="Previous" onClick={() => apiCal()?.prev()}><ChevronLeft /></Button>
                  <Button variant="secondary" size="sm" onClick={() => apiCal()?.today()}>Today</Button>
                  <Button variant="secondary" size="icon-sm" aria-label="Next" onClick={() => apiCal()?.next()}><ChevronRight /></Button>
                  <h2 className="ml-2 text-sm font-semibold sm:text-base" aria-live="polite">{title}</h2>
                </div>
                <div className="flex flex-wrap items-center gap-3">
                  <label className="flex items-center gap-2 text-caption text-muted-foreground">
                    <Switch checked={showTasks} onCheckedChange={setShowTasks} aria-label="Show tasks" /> Tasks
                  </label>
                  <Segmented
                    label="Calendar view"
                    value={view}
                    onChange={(v) => {
                      setView(v);
                      apiCal()?.changeView(v);
                    }}
                    options={VIEWS}
                  />
                </div>
              </div>
              <div className="lifeos-calendar">
                <FullCalendar
                  ref={calRef}
                  plugins={[dayGridPlugin, timeGridPlugin, listPlugin, interactionPlugin, luxonPlugin]}
                  initialView={view}
                  timeZone={prefs.data.timezone}
                  firstDay={prefs.data.week_starts_on === "sunday" ? 0 : 1}
                  eventTimeFormat={{ hour: "numeric", minute: "2-digit", hour12: prefs.data.time_format === "12h" }}
                  slotLabelFormat={{ hour: "numeric", minute: "2-digit", hour12: prefs.data.time_format === "12h" }}
                  headerToolbar={false}
                  height="auto"
                  contentHeight={isDesktop ? 640 : "auto"}
                  nowIndicator
                  selectable
                  selectMirror
                  dayMaxEvents={3}
                  scrollTime="07:00:00"
                  events={fetchEvents}
                  datesSet={(arg) => setTitle(arg.view.title)}
                  select={(arg: DateSelectArg) => {
                    setSeed({ start: arg.allDay ? arg.startStr.slice(0, 10) : arg.startStr.slice(0, 16), end: arg.allDay ? arg.startStr.slice(0, 10) : arg.endStr.slice(0, 16), allDay: arg.allDay });
                    apiCal()?.unselect();
                  }}
                  eventClick={(arg: EventClickArg) => {
                    arg.jsEvent.preventDefault();
                    openItem(arg.event.extendedProps as CalendarItem);
                  }}
                  noEventsContent="No events in this range. Select a time to add one."
                />
              </div>
            </CardContent>
          </Card>
          <div className="grid content-start gap-4">
            <Upcoming prefs={prefs.data} onOpen={openItem} />
          </div>
          {(seed || editing) && (
            <EventDialog
              prefs={prefs.data}
              event={editing?.event ?? null}
              occurrence={editing?.occurrence}
              seed={seed}
              onSaved={refetch}
              onClose={() => {
                setSeed(null);
                setEditing(null);
                if (params.get("event")) setParams((p) => { p.delete("event"); return p; }, { replace: true });
              }}
            />
          )}
        </div>
      )}
    </>
  );
}
