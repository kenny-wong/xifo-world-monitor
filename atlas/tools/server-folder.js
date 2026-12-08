import { existsSync, readdirSync, readFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

// The World monitor's folder (this atlas lives in its atlas/ folder).
const MONITOR = resolve(dirname(fileURLToPath(import.meta.url)), "../..");

// The kit folder as the World monitor finds it (world_monitor_paths.find_kit): XIFO_KIT, else the folder holding the
// monitor or one beside it that has launcher_core.py, else C:\FFXISOLO.
export function kitFolder(env = process.env, monitor = MONITOR) {
  if (env.XIFO_KIT) return env.XIFO_KIT;
  const parent = dirname(monitor);
  let beside = [];
  try {
    beside = readdirSync(parent).sort().map((n) => join(parent, n)).filter((f) => resolve(f) !== resolve(monitor));
  } catch { /* unreadable */ }
  return [parent, monitor, ...beside, "C:/FFXISOLO"].find((f) => existsSync(join(f, "launcher_core.py"))) || "";
}

// The game server folder: the argument, else XIFO_SERVER, else server_dir in the kit's config.json.
export function serverFolder(arg, env = process.env, monitor = MONITOR) {
  if (arg) return arg;
  if (env.XIFO_SERVER) return env.XIFO_SERVER;
  const kit = kitFolder(env, monitor);
  try {
    return JSON.parse(readFileSync(join(kit, "config.json"), "utf8").replace(/^\uFEFF/, "")).server_dir || "";
  } catch {
    return "";
  }
}
