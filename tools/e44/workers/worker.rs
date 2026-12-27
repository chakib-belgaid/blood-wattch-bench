use std::io::{self, BufRead, Write};

fn step(x: u32) -> u32 {
    x.wrapping_mul(1664525).wrapping_add(1013904223)
}

fn backlog(mut x: u32, n: u32) -> u64 {
    let (mut q, mut total) = (0_i32, 0_u64);
    for _ in 0..n {
        x = step(x);
        q = (q + (x >> 28) as i32 - 7 - ((x >> 20) & 1) as i32).clamp(0, 127);
        total += q as u64;
    }
    total
}

fn bins(mut x: u32, n: u32) -> u64 {
    let mut hits = [0_u64; 256];
    for _ in 0..n {
        x = step(x);
        hits[(x >> 24) as usize] += 1;
    }
    hits.iter().map(|h| h * h).sum()
}

fn main() -> io::Result<()> {
    let mut out = io::stdout().lock();
    for line in io::stdin().lock().lines() {
        let line = line?;
        let mut words = line.split_ascii_whitespace();
        let id = words.next().unwrap();
        let kind = words.next().unwrap();
        let seed = words.next().unwrap().parse().unwrap();
        let n = words.next().unwrap().parse().unwrap();
        let value = if kind == "bins" {
            bins(seed, n)
        } else {
            backlog(seed, n)
        };
        writeln!(out, "{id} {value}")?;
        out.flush()?;
    }
    Ok(())
}
