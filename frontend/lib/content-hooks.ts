"use client";

import { useEffect, useSyncExternalStore } from "react";

import { AUTH_CHANGE_EVENT, fetchMe } from "@/lib/auth";
import {
  ensureContent,
  getContentSnapshot,
  subscribeContent,
  type PublicContent,
  type UtilityOption,
} from "@/lib/content";
import { DEFAULT_UTILITIES } from "@/lib/content-defaults";

const EMPTY_CONTENT: PublicContent | null = null;

export function useContent(): PublicContent | null {
  const content = useSyncExternalStore(
    subscribeContent,
    getContentSnapshot,
    () => EMPTY_CONTENT,
  );
  useEffect(() => {
    void ensureContent();
  }, []);
  return content;
}

export function useCopy(key: string, fallback: string): string {
  const content = useContent();
  return content?.blocks.find((block) => block.key === key)?.text ?? fallback;
}

export function useCopyMeta(key: string): { locked: boolean; maxLength: number } {
  const content = useContent();
  const block = content?.blocks.find((item) => item.key === key);
  return {
    locked: block?.locked ?? false,
    maxLength: block?.max_length ?? 300,
  };
}

let adminFlag = false;
let adminListening = false;
const adminListeners = new Set<() => void>();

function emitAdmin(): void {
  adminListeners.forEach((listener) => listener());
}

function subscribeAdmin(listener: () => void): () => void {
  adminListeners.add(listener);
  return () => adminListeners.delete(listener);
}

function readAdmin(): boolean {
  return adminFlag;
}

function ensureAdmin(): void {
  if (adminListening || typeof window === "undefined") return;
  adminListening = true;
  const load = () => {
    void fetchMe()
      .then((me) => {
        adminFlag = me.role === "admin";
        emitAdmin();
      })
      .catch(() => {
        adminFlag = false;
        emitAdmin();
      });
  };
  load();
  window.addEventListener(AUTH_CHANGE_EVENT, load);
}

export function useIsAdmin(): boolean {
  const isAdmin = useSyncExternalStore(subscribeAdmin, readAdmin, () => false);
  useEffect(() => {
    ensureAdmin();
  }, []);
  return isAdmin;
}

export function useUtilityOptions(): UtilityOption[] {
  const content = useContent();
  return content?.utilities.length ? content.utilities : DEFAULT_UTILITIES;
}
