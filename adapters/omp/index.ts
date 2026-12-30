import { attach } from "../pi/bridge.ts";

export default function codeGuard(api: Parameters<typeof attach>[0]) {
  attach(api, "omp");
}
