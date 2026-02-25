import { useState, useEffect } from "react";

export interface GroupStatus {
  group_name: string;
  mailbox_id: string;
  status: "OK" | "WARNING" | "ALERTING";
  last_seen_at: string | null;
  last_checked_at: string | null;
  last_alert_sent_at: string | null;
  alert_count: number;
  interval_minutes: number;
  elapsed_minutes: number | null;
}

export interface HealthSummary {
  total_groups: number;
  active_alerts: number;
  active_warnings: number;
  ok_count: number;
  last_checked_at: string | null;
}

export interface AlertEntry {
  id: number;
  group_name: string;
  status: string;
  message: string;
  triggered_at: string;
}

export function useStatusStream() {
  const [groups, setGroups] = useState<GroupStatus[]>([]);
  const [connected, setConnected] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const es = new EventSource("/api/stream");

    es.onopen = () => {
      setConnected(true);
      setError(null);
    };

    es.onmessage = (event) => {
      try {
        setGroups(JSON.parse(event.data));
      } catch {
        setError("Failed to parse stream data");
      }
    };

    es.onerror = () => {
      setConnected(false);
      setError("SSE connection lost — retrying…");
    };

    return () => es.close();
  }, []);

  return { groups, connected, error };
}
