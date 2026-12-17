import { AppStatusStore } from "./AppStatusStore";

export class RootStore {
  readonly appStatusStore: AppStatusStore;

  constructor(appStatusStore?: AppStatusStore) {
    this.appStatusStore = appStatusStore ?? new AppStatusStore();
  }
}
