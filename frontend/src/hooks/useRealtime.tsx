import { useQueryClient } from "@tanstack/react-query";
import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { io, type Socket } from "socket.io-client";
import { toast } from "sonner";
import { copyText } from "@/hooks/useCopy";
import type { RealtimeNewMessage } from "@/types";

type Status = "connecting" | "connected" | "disconnected";
const RealtimeContext = createContext<Status>("disconnected");

const LIVE_KEYS = [["messages"], ["otp"], ["stats"], ["mailboxes"], ["activity"]];

/** Connects to Socket.IO (cookie-authenticated) and keeps queries fresh. */
export function RealtimeProvider({ children, enabled }: { children: ReactNode; enabled: boolean }) {
  const qc = useQueryClient();
  const [status, setStatus] = useState<Status>("disconnected");

  useEffect(() => {
    if (!enabled) return;
    if (import.meta.env.VITE_REALTIME === "polling") {
      // Serverless hosting has no Socket.IO server, so refresh on a timer instead.
      setStatus("connected");
      const timer = window.setInterval(() => {
        if (document.visibilityState === "visible") {
          LIVE_KEYS.forEach((queryKey) => qc.invalidateQueries({ queryKey }));
        }
      }, 6_000);
      return () => {
        window.clearInterval(timer);
        setStatus("disconnected");
      };
    }
    setStatus("connecting");
    const socket: Socket = io({
      path: "/socket.io",
      withCredentials: true,
      transports: ["websocket", "polling"],
      reconnectionDelayMax: 10_000,
    });
    const refresh = () => LIVE_KEYS.forEach((queryKey) => qc.invalidateQueries({ queryKey }));

    socket.on("connect", () => setStatus("connected"));
    socket.on("disconnect", () => setStatus("disconnected"));
    socket.on("connect_error", () => setStatus("disconnected"));
    socket.on("message:new", (payload: RealtimeNewMessage) => {
      refresh();
      const { message, otp } = payload;
      if (otp) {
        toast(`OTP ${otp.code}`, {
          description: `${message.sender_name || message.sender} → ${message.recipient}`,
          action: { label: "Copy", onClick: () => void copyText(otp.code) },
          duration: 15_000,
        });
      } else {
        toast(message.subject || "(no subject)", {
          description: `New email from ${message.sender_name || message.sender}`,
        });
      }
    });
    socket.on("messages:expired", refresh);

    return () => {
      socket.removeAllListeners();
      socket.disconnect();
      setStatus("disconnected");
    };
  }, [enabled, qc]);

  return <RealtimeContext.Provider value={status}>{children}</RealtimeContext.Provider>;
}

export function useRealtimeStatus() {
  return useContext(RealtimeContext);
}
