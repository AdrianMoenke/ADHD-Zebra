// frontend/src/utils/useNotifications.ts

import { useCallback, useEffect, useState } from "react";

type NotificationPermission = "default" | "granted" | "denied";

interface UseNotificationsReturn {
  /** Current permission state */
  permission: NotificationPermission;
  /** Whether notifications are supported by the browser */
  isSupported: boolean;
  /** Request notification permission from user */
  requestPermission: () => Promise<boolean>;
  /** Send a notification (only works if permission granted and tab not focused) */
  notify: (title: string, options?: NotificationOptions) => void;
}

/**
 * Hook for managing browser notifications.
 *
 * Notifications are only shown when the tab is not focused (document.hidden).
 * This is useful for long-running tasks where the user might switch tabs.
 */
export function useNotifications(): UseNotificationsReturn {
  const isSupported = typeof window !== "undefined" && "Notification" in window;

  const [permission, setPermission] = useState<NotificationPermission>(
    isSupported ? (Notification.permission as NotificationPermission) : "denied"
  );

  // Sync permission state if it changes externally
  useEffect(() => {
    if (!isSupported) return;

    const checkPermission = () => {
      setPermission(Notification.permission as NotificationPermission);
    };

    // Check on visibility change (user might have changed permission in settings)
    document.addEventListener("visibilitychange", checkPermission);
    return () => document.removeEventListener("visibilitychange", checkPermission);
  }, [isSupported]);

  const requestPermission = useCallback(async (): Promise<boolean> => {
    if (!isSupported) return false;

    if (Notification.permission === "granted") {
      setPermission("granted");
      return true;
    }

    if (Notification.permission === "denied") {
      setPermission("denied");
      return false;
    }

    try {
      const result = await Notification.requestPermission();
      setPermission(result as NotificationPermission);
      return result === "granted";
    } catch {
      // Some browsers don't support the promise-based API
      return false;
    }
  }, [isSupported]);

  const notify = useCallback(
    (title: string, options?: NotificationOptions) => {
      // Only notify if permission granted AND tab is not focused
      if (!isSupported || permission !== "granted") return;
      if (!document.hidden) return; // Tab is focused, no need to notify

      try {
        const notification = new Notification(title, {
          icon: "/favicon.ico",
          badge: "/favicon.ico",
          ...options,
        });

        // Auto-close after 5 seconds
        setTimeout(() => notification.close(), 5000);

        // Focus window when notification is clicked
        notification.onclick = () => {
          window.focus();
          notification.close();
        };
      } catch (error) {
        console.warn("Failed to show notification:", error);
      }
    },
    [isSupported, permission]
  );

  return {
    permission,
    isSupported,
    requestPermission,
    notify,
  };
}
