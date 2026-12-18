import { useNow } from "./useNow";
import { useState } from "react";
import { useInfiniteQuery } from "@tanstack/react-query";
import { useAuth } from "./session";
import { fetchUpcomingEvents } from "./api";
import { CURATED_EVENTS } from "./catalog";

export function useProgram() {
  const now = useNow();
  const { user, isLoading } = useAuth();
  const query = useInfiniteQuery({
    queryKey: ["events", "program", user?.id],
    enabled: !!user,
    initialPageParam: 1,
    queryFn: ({ pageParam }) =>
      fetchUpcomingEvents({ page: pageParam, page_size: 60 }),
    getNextPageParam: (p) =>
      p.page * p.page_size < p.total ? p.page + 1 : undefined,
    retry: false,
  });
  const items = query.data?.pages.flatMap((p) => p.items) ?? [];
  const demo = !user || (!query.isError && !query.isLoading && !items.length);
  return {
    items: demo
      ? CURATED_EVENTS.filter((e) => Date.parse(e.start_datetime) > now).sort(
          (a, b) => Date.parse(a.start_datetime) - Date.parse(b.start_datetime),
        )
      : items,
    demo,
    loading: isLoading || query.isLoading,
    query,
  };
}
export const localDate = (iso: string) =>
  new Date(iso).toLocaleDateString("en-GB", {
    weekday: "short",
    day: "numeric",
    month: "short",
    year: "numeric",
  });
export function useSaved() {
  const { user } = useAuth();
  const key = "eventra:saved:" + (user?.id ?? "guest");
  const [memory, setMemory] = useState<{ key: string; ids: string[] }>();
  const [failed, setFailed] = useState(false);
  function read(): string[] {
    if (memory?.key === key) return memory.ids;
    try {
      const list = JSON.parse(localStorage.getItem(key) ?? "[]");
      return Array.isArray(list) ? list : [];
    } catch {
      return [];
    }
  }
  const ids = read();
  function toggle(id: string) {
    const next = ids.includes(id) ? ids.filter((i) => i !== id) : [...ids, id];
    setMemory({ key, ids: next });
    try {
      localStorage.setItem(key, JSON.stringify(next));
      setFailed(false);
    } catch {
      setFailed(true);
    }
  }
  return { ids, toggle, failed };
}
