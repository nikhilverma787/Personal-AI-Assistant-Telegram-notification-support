import { useContext } from "react";
import { StoreContext } from "../app/storeContextValue";
import type { RootStore } from "../stores/RootStore";

export function useStores(): RootStore {
  const context = useContext(StoreContext);
  if (!context) {
    throw new Error("useStores must be used within a StoreProvider");
  }
  return context;
}
