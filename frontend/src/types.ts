// Mirrors backend/config.py. Emptied number fields are null, which the backend rejects with a message.
export interface KeywordGroup {
    name: string;
    mailbox_id: string;
    sender_filter: string | null;
    keywords: string[];
    patterns: string[];
    matching_mode: string;
    interval_minutes: number | null;
    alert_cooldown_minutes: number | null;
}

export interface Mailbox {
    id: string;
    host: string;
    port: number;
    tls: boolean;
    username: string;
    password_env: string;
}

export interface AppConfig {
    mailboxes: Mailbox[];
    keyword_groups: KeywordGroup[];
    alerting: {
        smtp_host: string;
        smtp_port: number;
        from_addr: string;
        to_addrs: string[];
        smtp_security: string;
        smtp_username: string | null;
        smtp_password_env: string | null;
    };
    polling_interval_seconds: number;
}
