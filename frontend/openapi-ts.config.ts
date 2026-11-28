import { defineConfig } from "@hey-api/openapi-ts";

// Types only: the app talks to the API through its own small fetch helpers.
export default defineConfig({
  input: process.env.OPENAPI_URL ?? "http://localhost:8000/openapi.json",
  output: "src/lib/api",
  plugins: ["@hey-api/typescript"],
});
