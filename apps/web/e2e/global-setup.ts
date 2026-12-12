import { runSeed } from "./seed";

export default function globalSetup(): void {
  runSeed("seed");
}
