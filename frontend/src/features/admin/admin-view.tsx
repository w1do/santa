"use client";

import { AuditPanel } from "@/features/admin/ui/audit-panel";
import { ConfigPanel } from "@/features/admin/ui/config-panel";
import { DonationsPanel } from "@/features/admin/ui/donations-panel";
import { DrawPanel } from "@/features/admin/ui/draw-panel";
import { UsersPanel } from "@/features/admin/ui/users-panel";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/shared/ui/tabs";

const tabs = [
  { value: "users", label: "Пользователи" },
  { value: "donations", label: "Донаты" },
  { value: "config", label: "Конфиг" },
  { value: "draw", label: "Розыгрыш и выплаты" },
  { value: "audit", label: "Аудит" },
];

export function AdminView() {
  return (
    <div className="space-y-4">
      <p className="max-w-3xl text-sm leading-relaxed text-muted">
        Управление участниками, донатами, датами игры и розыгрышем призов. Все изменения применяются сразу и попадают в
        журнал аудита.
      </p>
      <Tabs defaultValue="users">
        <TabsList aria-label="Разделы админки">
          {tabs.map((tab) => (
            <TabsTrigger key={tab.value} value={tab.value}>
              {tab.label}
            </TabsTrigger>
          ))}
        </TabsList>
        <TabsContent value="users">
          <UsersPanel />
        </TabsContent>
        <TabsContent value="donations">
          <DonationsPanel />
        </TabsContent>
        <TabsContent value="config">
          <ConfigPanel />
        </TabsContent>
        <TabsContent value="draw">
          <DrawPanel />
        </TabsContent>
        <TabsContent value="audit">
          <AuditPanel />
        </TabsContent>
      </Tabs>
    </div>
  );
}
