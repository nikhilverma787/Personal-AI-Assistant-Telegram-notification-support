export interface LivenessStatus {
  status: "ok";
  service: string;
  environment: string;
}

export interface ReadinessStatus {
  status: "ready" | "not_ready";
  checks: {
    database: "ok" | "error";
  };
}
