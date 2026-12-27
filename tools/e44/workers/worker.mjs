import { createInterface } from "node:readline";
import { stdin, stdout } from "node:process";

function backlog(x, n) {
  let total = 0, q = 0;
  for (let i = 0; i < n; ++i) {
    x = (Math.imul(x, 1664525) + 1013904223) | 0;
    q = Math.max(0, Math.min(127, q + (x >>> 28) - 7 - ((x >>> 20) & 1)));
    total += q;
  }
  return total;
}

function bins(x, n) {
  const hits = new Uint32Array(256);
  for (let i = 0; i < n; ++i) {
    x = (Math.imul(x, 1664525) + 1013904223) | 0;
    ++hits[x >>> 24];
  }
  let total = 0;
  for (const h of hits) total += h * h;
  return total;
}

createInterface({ input: stdin, terminal: false }).on("line", (line) => {
  const [id, kind, seed, n] = line.split(" ");
  const job = kind === "bins" ? bins : backlog;
  stdout.write(id + " " + job(+seed, +n) + "\n");
});
