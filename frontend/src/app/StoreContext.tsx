import { useState, type ReactNode } from "react";
import { RootStore } from "../stores/RootStore";
import { StoreContext } from "./storeContextValue";

interface StoreProviderProps {
  store?: RootStore;
  children: ReactNode;
}

export function StoreProvider({ store, children }: StoreProviderProps) {
  const [defaultStore] = useState(() => store ?? new RootStore());
  return (
    <StoreContext.Provider value={store ?? defaultStore}>
      {children}
    </StoreContext.Provider>
  );
}
