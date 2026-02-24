import { useState, useEffect } from "react";

export interface GroupStatus {
    group_name: string;
    status: "OK" | "WARNING" | "ALERTING";
    last_seen_at: string | null;
    last_checked_at: string;
    interval_minutes: number;
    elapsed_minutes: number;
}

export function useStatusStream() {
    const [groups, setGroups] = useState<GroupStatus[]>([]);

    useEffect(() => {
        const es = new EventSource("/api/stream");

        es.onmessage = (event) => {
            try {
                setGroups(JSON.parse(event.data));
            } catch (e) {
                console.error("Failed to parse SSE data", e);
            }
        };

        es.onerror = () => {
            console.error("SSE connection lost, retrying...");
        };

        return () => es.close(); // cleanup on unmount
    }, []);

    return groups;
}
