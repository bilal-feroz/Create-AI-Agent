// The whole demo on Railway: https://docs.railway.com/infrastructure-as-code
// docs/runbook.md says how to apply this. LLM_API_KEY is typed into Railway's own page and never stands here.

import { database, defineRailway, github, preserve, project, service } from "railway/iac";

const SINGAPORE = "asia-southeast1-eqsg3a";
const AWAKE = { sleepApplication: false };

// Each part builds from its own folder, only when that folder changed, and a push waits for the checks on GitHub.
const from = (folder: "backend" | "web") => ({
  source: github("bilal-feroz/Create-AI-Agent", { branch: "main", rootDirectory: `/${folder}`, checkSuites: true }),
  build: { builder: "DOCKERFILE" as const, dockerfilePath: "Dockerfile", watchPatterns: [`/${folder}/**`] },
  replicas: { [SINGAPORE]: 1 },
  deploy: AWAKE,
});

export default defineRailway(() => {
  // Version 16 is the one the tests run on.
  const db = database("postgres", "postgres", {
    image: "ghcr.io/railwayapp-templates/postgres-ssl:16",
    region: SINGAPORE,
  });

  const api = service("api", {
    ...from("backend"),
    preDeploy: "alembic upgrade head",
    healthcheck: "/healthz",
    env: {
      PORT: "8000",
      DATABASE_URL: db.env.DATABASE_URL,
      SESSION_SECRET: { generator: "${{secret(64)}}" },
      APP_MODE: "demo",
      LLM_MODE: "auto",
      LLM_API_KEY: preserve(),
      // People in one office or hall share an address, so they count as one visitor.
      LLM_READINGS_PER_VISITOR: "60",
    },
  });

  const worker = service("worker", {
    ...from("backend"),
    start: "python -m app.worker",
    // The codes for a handover are made from the secret, so both need the same one.
    env: { DATABASE_URL: db.env.DATABASE_URL, SESSION_SECRET: api.env.SESSION_SECRET, APP_MODE: "demo" },
  });

  // The only public part. It passes /api on to the API.
  const web = service("web", {
    ...from("web"),
    healthcheck: "/api/healthz",
    env: { PORT: "3000", API_BASE_URL: "${{api.RAILWAY_PRIVATE_DOMAIN}}:8000" },
  });

  return project("aftershow", { resources: [db, api, worker, web] });
});
