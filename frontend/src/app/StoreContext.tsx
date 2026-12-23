import { useRef, type ReactNode } from "react";
import { RootStore } from "../stores/RootStore";
import { StoreContext } from "./storeContextValue";

interface StoreProviderProps {
  store?: RootStore;
  children: ReactNode;
}

export function StoreProvider({ store, children }: StoreProviderProps) {
  const defaultStoreRef = useRef<RootStore | null>(null);
  if (!store && defaultStoreRef.current === null) {
    defaultStoreRef.current = new RootStore();
  }
  const activeStore = store ?? defaultStoreRef.current!;
  return <StoreContext.Provider value={activeStore}>{children}</StoreContext.Provider>;
}
