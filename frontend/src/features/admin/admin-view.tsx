"use client";

import dynamic from "next/dynamic";
import { useState } from "react";

import { Skeleton } from "@/shared/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/shared/ui/tabs";

const panelLoading = () => (
  <div className="space-y-2" aria-hidden="true">
    <Skeleton className="h-12 rounded-2xl" />
    <Skeleton className="h-12 rounded-2xl" />
    <Skeleton className="h-12 rounded-2xl" />
  </div>
);

const UsersPanel = dynamic(() => import("@/features/admin/ui/users-panel").then((module) => module.UsersPanel), {
  ssr: false,
  loading: panelLoading,
});

const DonationsPanel = dynamic(
  () => import("@/features/admin/ui/donations-panel").then((module) => module.DonationsPanel),
  { ssr: false, loading: panelLoading },
);

const ConfigPanel = dynamic(() => import("@/features/admin/ui/config-panel").then((module) => module.ConfigPanel), {
  ssr: false,
  loading: panelLoading,
});

const DrawPanel = dynamic(() => import("@/features/admin/ui/draw-panel").then((module) => module.DrawPanel), {
  ssr: false,
  loading: panelLoading,
});

const AuditPanel = dynamic(() => import("@/features/admin/ui/audit-panel").then((module) => module.AuditPanel), {
  ssr: false,
  loading: panelLoading,
});

const tabs = [
  { value: "users", label: "Пользователи" },
  { value: "donations", label: "Донаты" },
  { value: "config", label: "Конфиг" },
  { value: "draw", label: "Розыгрыш и выплаты" },
  { value: "audit", label: "Аудит" },
];

export function AdminView() {
  const [activeTab, setActiveTab] = useState("users");
  const [visitedTabs, setVisitedTabs] = useState<Set<string>>(() => new Set(["users"]));

  const handleTabChange = (value: string) => {
    setActiveTab(value);
    setVisitedTabs((current) => {
      if (current.has(value)) {
        return current;
      }

      const next = new Set(current);
      next.add(value);
      return next;
    });
  };

  return (
    <div className="space-y-4">
      <p className="max-w-3xl text-sm leading-relaxed text-muted">
        Управление участниками, донатами, датами игры и розыгрышем призов. Все изменения применяются сразу и попадают в
        журнал аудита.
      </p>
      <Tabs value={activeTab} onValueChange={handleTabChange}>
        <TabsList aria-label="Разделы админки">
          {tabs.map((tab) => (
            <TabsTrigger key={tab.value} value={tab.value}>
              {tab.label}
            </TabsTrigger>
          ))}
        </TabsList>
        <TabsContent value="users">
          {visitedTabs.has("users") ? <UsersPanel /> : null}
        </TabsContent>
        <TabsContent value="donations">
          {visitedTabs.has("donations") ? <DonationsPanel /> : null}
        </TabsContent>
        <TabsContent value="config">
          {visitedTabs.has("config") ? <ConfigPanel /> : null}
        </TabsContent>
        <TabsContent value="draw">
          {visitedTabs.has("draw") ? <DrawPanel /> : null}
        </TabsContent>
        <TabsContent value="audit">
          {visitedTabs.has("audit") ? <AuditPanel /> : null}
        </TabsContent>
      </Tabs>
    </div>
  );
}
