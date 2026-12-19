import { Bookmark, FileText, Lightbulb, NotebookPen } from "lucide-react";
import { useSearchParams } from "react-router";
import { PageHeader } from "@/components/ui/page-header";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { BookmarksView } from "./BookmarksView";
import { DocumentsView } from "./DocumentsView";
import { IdeasView } from "./IdeasView";
import { NotesView } from "./NotesView";

const TABS = ["notes", "ideas", "bookmarks", "documents"] as const;

export function VaultPage() {
  const [params, setParams] = useSearchParams();
  const raw = params.get("tab");
  const tab = TABS.includes(raw as (typeof TABS)[number]) ? (raw as string) : "notes";
  return (
    <>
      <PageHeader title="My Vault" description="Everything you want to keep: notes, ideas, links and files. Private to your account." />
      <Tabs value={tab} onValueChange={(v) => setParams({ tab: v }, { replace: true })}>
        <TabsList className="max-w-full justify-start overflow-x-auto">
          <TabsTrigger value="notes"><NotebookPen /> Notes</TabsTrigger>
          <TabsTrigger value="ideas"><Lightbulb /> Ideas</TabsTrigger>
          <TabsTrigger value="bookmarks"><Bookmark /> Bookmarks</TabsTrigger>
          <TabsTrigger value="documents"><FileText /> Documents</TabsTrigger>
        </TabsList>
        <TabsContent value="notes"><NotesView /></TabsContent>
        <TabsContent value="ideas"><IdeasView /></TabsContent>
        <TabsContent value="bookmarks"><BookmarksView /></TabsContent>
        <TabsContent value="documents"><DocumentsView /></TabsContent>
      </Tabs>
    </>
  );
}
