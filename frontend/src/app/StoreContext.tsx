import type { ReactNode } from "react";
import { RootStore } from "../stores/RootStore";
import { StoreContext } from "./storeContextValue";

interface StoreProviderProps {
  store?: RootStore;
  children: ReactNode;
}

export function StoreProvider({ store, children }: StoreProviderProps) {
  const rootStore = store ?? new RootStore();
  return <StoreContext.Provider value={rootStore}>{children}</StoreContext.Provider>;
}
