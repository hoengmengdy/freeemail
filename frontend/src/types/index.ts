export interface User {
  id: string;
  email: string;
  created_at: string;
  last_login_at: string | null;
}

export interface Pagination {
  page: number;
  per_page: number;
  total: number;
  pages: number;
}

export interface Paginated<T> {
  items: T[];
  pagination: Pagination;
}

export type DomainStatus = "pending" | "verified" | "failed" | "disabled";

export interface DomainCheck {
  checked_at: string;
  txt_ok: boolean;
  mx_ok: boolean;
  found_mx: string[];
  expected_mx: string[];
  expected_txt: string;
  txt_found: boolean;
}

export interface Domain {
  id: string;
  domain_name: string;
  provider: string;
  status: DomainStatus;
  verification_txt_record: string;
  last_check: DomainCheck | null;
  verified_at: string | null;
  created_at: string;
  mailbox_count?: number;
}

export interface DomainList {
  items: Domain[];
  allow_unverified: boolean;
  expected_mx: Record<string, string[]>;
}

export type MailboxStatus = "active" | "disabled" | "expired";

export interface Mailbox {
  id: string;
  email_address: string;
  domain_id: string;
  status: MailboxStatus;
  label: string | null;
  received_count: number;
  last_received_at: string | null;
  created_at: string;
  expires_at: string | null;
  message_count?: number;
}

export interface Attachment {
  id: string;
  filename: string;
  content_type: string;
  size_bytes: number;
  is_unsafe: boolean;
}

export interface MessageSummary {
  id: string;
  mailbox_id: string;
  sender: string;
  sender_name: string | null;
  recipient: string;
  subject: string;
  preview: string;
  received_at: string;
  expires_at: string;
  is_read: boolean;
  has_html: boolean;
  attachment_count: number;
  otp: string | null;
}

export interface OTPCode {
  id: string;
  message_id: string;
  code: string;
  confidence: number;
  detected_at: string;
  sender?: string;
  sender_name?: string | null;
  subject?: string;
  recipient?: string;
  mailbox_id?: string;
  expires_at?: string;
}

export interface MessageDetail extends MessageSummary {
  body_text: string;
  sanitized_body_html: string | null;
  blocked_remote_images: number;
  attachments: Attachment[];
  otp_codes: OTPCode[];
}

export interface UsagePoint {
  bucket: string;
  received: number;
  otp: number;
  expired: number;
}

export interface Stats {
  total_mailboxes: number;
  active_mailboxes: number;
  received_messages: number;
  detected_otp: number;
  expired_messages: number;
  live_messages: number;
  unread_messages: number;
  live_otp: number;
  usage_chart: UsagePoint[];
}

export interface Activity {
  id: string;
  action: string;
  details: Record<string, unknown>;
  created_at: string;
}

export interface Settings {
  message_retention_minutes: number;
  otp_enabled: boolean;
  otp_min_length: number;
  otp_max_length: number;
  otp_keywords: string[];
  otp_trusted_senders: string[];
  otp_ignored_senders: string[];
  block_remote_images: boolean;
}

export interface HealthCheck {
  ok: boolean;
  error?: string;
  [key: string]: unknown;
}

export interface SystemHealth {
  database: HealthCheck;
  redis: HealthCheck;
  workers: HealthCheck;
  backup: { configured: boolean; count?: number; last_backup_at?: string | null; last_backup_size?: number };
  email_provider: {
    name: string;
    webhook_secret_configured: boolean;
    webhook_path: string;
    expected_mx: string[];
  };
  security: {
    secure_cookies: boolean;
    csrf_protection: boolean;
    allow_unverified_domains: boolean;
    cors_origins: string[];
    rate_limit_default: string;
  };
  limits: { max_mailboxes: number; max_bulk_generate: number };
  environment: string;
}

export interface RealtimeNewMessage {
  message: MessageSummary;
  otp: OTPCode | null;
}
