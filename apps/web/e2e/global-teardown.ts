import { runSeed } from "./seed";

export default function globalTeardown(): void {
  runSeed("clean");
}
