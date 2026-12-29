//! Vote-interest sweep for the MoonBlokz FR37 vote rules as built in Story 7.2:
//! (1) interest av += min(floor(av*vi/vs), vs); (2) one vs credit per named
//! node (DEC-176); (3) creator reset; (4) liveness credit ceil(vs/vi) to the
//! creator of block s-H unless it is the creator of s (DEC-178). Creator order:
//! highest vote, ties to the lower id. vs = 1000, H = 50. Not the radio
//! simulator: no timing, grace or approvals (as the KB's earlier vote models).

const VS: u64 = 1000;
const H: usize = 50;

struct Rng(u64);
impl Rng {
    fn next(&mut self) -> u64 {
        self.0 ^= self.0 << 13;
        self.0 ^= self.0 >> 7;
        self.0 ^= self.0 << 17;
        self.0
    }
    fn below(&mut self, n: usize) -> usize {
        (self.next() % n as u64) as usize
    }
    fn chance(&mut self, p_per_mille: u64) -> bool {
        self.next() % 1000 < p_per_mille
    }
}

#[derive(Clone)]
struct Chain {
    av: Vec<u64>,
    creators: Vec<usize>, // creator of every block, by sequence
    vi: u64,
    hold: Vec<usize>,     // late-node hold: last held block index (exclusive) per node
}

impl Chain {
    fn new(n: usize, vi: u64) -> Self {
        Chain { av: vec![0; n], creators: Vec::new(), vi, hold: vec![0; n] }
    }
    fn top(&self, allowed: impl Fn(usize) -> bool) -> usize {
        let mut best = usize::MAX;
        for i in 0..self.av.len() {
            if !allowed(i) {
                continue;
            }
            if best == usize::MAX || self.av[i] > self.av[best] {
                best = i;
            }
        }
        best
    }
    fn top_all(&self) -> usize {
        self.top(|_| true)
    }
    /// Applies one block by `creator` crediting `targets` (deduplicated here).
    fn apply(&mut self, creator: usize, targets: &[usize], extra_reset: &[usize]) {
        let s = self.creators.len();
        let vi = self.vi;
        for v in self.av.iter_mut() {
            *v += (*v * vi / VS).min(VS);
        }
        let mut seen: Vec<usize> = Vec::with_capacity(targets.len());
        for &t in targets {
            if !seen.contains(&t) {
                seen.push(t);
                if self.hold[t] <= s {
                    self.av[t] += VS;
                }
            }
        }
        self.av[creator] = 0;
        for &r in extra_reset {
            self.av[r] = 0;
        }
        if s >= H && vi > 0 {
            let n = self.creators[s - H];
            if n != creator && !extra_reset.contains(&n) && self.hold[n] <= s {
                self.av[n] += VS.div_ceil(vi);
            }
        }
        self.creators.push(creator);
    }
}

fn coalition_ids(n: usize, share_pct: usize) -> Vec<bool> {
    // Spread over the id range (every k-th id) so id ties favour no side.
    let k = (100 / share_pct).max(1);
    (0..n).map(|i| i % k == 1).collect()
}

/// E1 (AR-020): longest private run from natural fork points. The coalition
/// (20 %) behaves honestly on the public chain; whenever a member tops the
/// order it forks privately: each private block credits up to 18 members
/// (the highest-voted, creator excluded), honest nodes earn only interest.
fn private_run(n: usize, vi: u64, t: usize, seed: u64) -> (usize, f64) {
    let coal = coalition_ids(n, 20);
    let mut rng = Rng(seed);
    let mut ch = Chain::new(n, vi);
    let mut forks = 0;
    let mut max_run = 0;
    let mut sum = 0usize;
    let mut s = 0;
    while forks < 300 && s < 200_000 {
        let c = ch.top_all();
        if s > 2000 && coal[c] {
            let mut p = ch.clone();
            let mut run = 0;
            while run < 51 {
                let top = p.top_all();
                if !coal[top] {
                    break;
                }
                let mut members: Vec<usize> = (0..n).filter(|&i| coal[i] && i != top).collect();
                members.sort_by(|a, b| p.av[*b].cmp(&p.av[*a]));
                members.truncate(18);
                p.apply(top, &members, &[]);
                run += 1;
            }
            forks += 1;
            sum += run;
            max_run = max_run.max(run);
        }
        let targets: Vec<usize> = (0..t).map(|_| rng.below(n)).collect();
        ch.apply(c, &targets, &[]);
        s += 1;
    }
    (max_run, sum as f64 / forks.max(1) as f64)
}

/// E2 (AR-003): vote steering — the popular 20 % receive 80 % of the votes;
/// their block share.
fn steering(n: usize, vi: u64, t: usize, seed: u64) -> f64 {
    let pop = coalition_ids(n, 20);
    let pops: Vec<usize> = (0..n).filter(|&i| pop[i]).collect();
    let rest: Vec<usize> = (0..n).filter(|&i| !pop[i]).collect();
    let mut rng = Rng(seed);
    let mut ch = Chain::new(n, vi);
    let (warm, run) = (5_000, 30_000);
    let mut hits = 0;
    for s in 0..warm + run {
        let c = ch.top_all();
        if s >= warm && pop[c] {
            hits += 1;
        }
        let targets: Vec<usize> = (0..t)
            .map(|_| if rng.chance(800) { pops[rng.below(pops.len())] } else { rest[rng.below(rest.len())] })
            .collect();
        ch.apply(c, &targets, &[]);
    }
    hits as f64 / run as f64
}

/// E3 (AR-003 residual) and E4 (AR-022): a 20 % coalition whose blocks credit
/// up to 18 of its members; honest blocks carry `t` votes. `censor`: the
/// coalition's blocks carry no honest vote and honest votes target honest
/// nodes only (AR-022); otherwise honest votes target any node. Coalition
/// block share over the second half, from start-up.
fn coalition_share(n: usize, vi: u64, t: usize, censor: bool, seed: u64) -> f64 {
    let coal = coalition_ids(n, 20);
    let honest: Vec<usize> = (0..n).filter(|&i| !coal[i]).collect();
    let mut rng = Rng(seed);
    let mut ch = Chain::new(n, vi);
    let total = 30_000;
    let mut hits = 0;
    for s in 0..total {
        let c = ch.top_all();
        let targets: Vec<usize> = if coal[c] {
            let mut m: Vec<usize> = (0..n).filter(|&i| coal[i] && i != c).collect();
            m.sort_by(|a, b| ch.av[*b].cmp(&ch.av[*a]));
            m.truncate(18);
            if !censor {
                m.truncate(18usize.saturating_sub(t));
                for _ in 0..t {
                    m.push(rng.below(n));
                }
            }
            m
        } else if censor {
            // Honest blocks carry `t` honest votes plus one coalition vote (a
            // member's transaction an honest creator includes for its fee) —
            // the coalition's way in from start-up.
            let mut v: Vec<usize> = (0..t).map(|_| honest[rng.below(honest.len())]).collect();
            let best = (0..n).filter(|&i| coal[i]).max_by_key(|&i| ch.av[i]).unwrap();
            v.push(best);
            v
        } else {
            (0..t).map(|_| rng.below(n)).collect()
        };
        if s >= total / 2 && coal[c] {
            hits += 1;
        }
        ch.apply(c, &targets, &[]);
    }
    hits as f64 / (total / 2) as f64
}

/// E5 (AR-021): blocks between two silent-coalition stalls with the DEC-337
/// reset + hold of min(H, 255) blocks; the coalition (5 members, lowest ids)
/// votes for each member in every block.
fn stall_gap(n: usize, vi: u64, t: usize, seed: u64) -> f64 {
    let coal: Vec<bool> = (0..n).map(|i| i < 5).collect();
    let honest: Vec<usize> = (5..n).collect();
    let members: Vec<usize> = (0..5).collect();
    let mut rng = Rng(seed);
    let mut ch = Chain::new(n, vi);
    let total = 20_000;
    let mut stalls = Vec::new();
    for s in 0..total {
        let top = ch.top_all();
        let mut targets: Vec<usize> = (0..t).map(|_| honest[rng.below(honest.len())]).collect();
        targets.extend(&members);
        if coal[top] {
            stalls.push(s);
            // the first honest node in order deviates; the evidence resets and holds the late list
            let mut order: Vec<usize> = (0..n).collect();
            order.sort_by(|a, b| ch.av[*b].cmp(&ch.av[*a]).then(a.cmp(b)));
            let x = *order.iter().find(|&&i| !coal[i]).unwrap();
            let late: Vec<usize> = order.iter().take_while(|&&i| i != x).copied().collect();
            ch.apply(x, &targets, &late);
            for &l in &late {
                ch.hold[l] = s + 1 + H.min(255);
            }
        } else {
            ch.apply(top, &targets, &[]);
        }
    }
    let warm: Vec<usize> = stalls.into_iter().filter(|&x| x >= total / 5).collect();
    if warm.len() < 2 {
        return f64::INFINITY;
    }
    (total - total / 5) as f64 / warm.len() as f64
}

/// E6: honest network rotation — the p99 and maximum wait (blocks) between two
/// creations of one node, and the share of nodes that never created.
fn rotation(n: usize, vi: u64, t: usize, seed: u64) -> (usize, usize, f64) {
    let mut rng = Rng(seed);
    let mut ch = Chain::new(n, vi);
    let (warm, run) = (5_000, 40_000);
    let mut last = vec![usize::MAX; n];
    let mut waits = Vec::new();
    let mut created = vec![false; n];
    for s in 0..warm + run {
        let c = ch.top_all();
        if s >= warm {
            if last[c] != usize::MAX {
                waits.push(s - last[c]);
            }
            created[c] = true;
        }
        last[c] = s;
        let targets: Vec<usize> = (0..t).map(|_| rng.below(n)).collect();
        ch.apply(c, &targets, &[]);
    }
    waits.sort();
    let p99 = waits[waits.len() * 99 / 100];
    let max = *waits.last().unwrap();
    let never = created.iter().filter(|c| !**c).count() as f64 / n as f64;
    (p99, max, never)
}

fn main() {
    let vis = [5u64, 10, 20, 30, 50, 100, 255];
    let ns = [30usize, 100, 300, 1000];
    let what = std::env::args().nth(1).unwrap_or_default();
    let seeds = [11u64, 23, 37];
    if what == "private" || what.is_empty() {
        println!("E1 private run (20 % coalition, 3 honest votes/block): max / mean over 300 fork points, worst of 3 seeds");
        for &vi in &vis {
            let row: Vec<String> = ns.iter().map(|&n| {
                let r: Vec<(usize, f64)> = seeds.iter().map(|&sd| private_run(n, vi, 3, sd)).collect();
                let mx = r.iter().map(|x| x.0).max().unwrap();
                let mean = r.iter().map(|x| x.1).sum::<f64>() / r.len() as f64;
                format!("{mx:>3} / {mean:>4.1}")
            }).collect();
            println!("vi {vi:>3}: {}", row.join(" | "));
        }
    }
    if what == "steering" || what.is_empty() {
        println!("E2 steering: popular 20 % block share, T=3 / T=18 (vote-proportional ~80 %, fair 20 %)");
        for &vi in &vis {
            let row: Vec<String> = ns.iter().map(|&n| {
                let a = seeds.iter().map(|&sd| steering(n, vi, 3, sd)).sum::<f64>() / 3.0;
                let b = seeds.iter().map(|&sd| steering(n, vi, 18, sd)).sum::<f64>() / 3.0;
                format!("{:>3.0}/{:>3.0}%", a * 100.0, b * 100.0)
            }).collect();
            println!("vi {vi:>3}: {}", row.join(" | "));
        }
    }
    if what == "coalition" || what.is_empty() {
        println!("E3 20 % coalition crediting its members: block share, T=1 / 3 / 18 (fair 20 %)");
        for &vi in &vis {
            let row: Vec<String> = ns.iter().map(|&n| {
                let v: Vec<String> = [1usize, 3, 18].iter().map(|&t| {
                    let x = seeds.iter().map(|&sd| coalition_share(n, vi, t, false, sd)).sum::<f64>() / 3.0;
                    format!("{:.0}", x * 100.0)
                }).collect();
                format!("{:>11}", v.join("/"))
            }).collect();
            println!("vi {vi:>3}: {}", row.join(" | "));
        }
        println!("E4 censoring 20 % coalition (AR-022; it also gets one vote into every honest block): honest block share, T=1 / T=3 (honest population 80 %)");
        for &vi in &vis {
            let row: Vec<String> = ns.iter().map(|&n| {
                let a = seeds.iter().map(|&sd| 1.0 - coalition_share(n, vi, 1, true, sd)).sum::<f64>() / 3.0;
                let b = seeds.iter().map(|&sd| 1.0 - coalition_share(n, vi, 3, true, sd)).sum::<f64>() / 3.0;
                format!("{:>3.0}/{:>3.0}%", a * 100.0, b * 100.0)
            }).collect();
            println!("vi {vi:>3}: {}", row.join(" | "));
        }
    }
    if what == "stall" || what.is_empty() {
        println!("E5 silent 5-member coalition: blocks between stalls (hold min(H,255)), T=1 / T=3");
        for &vi in &vis {
            let row: Vec<String> = ns.iter().map(|&n| {
                let a = seeds.iter().map(|&sd| stall_gap(n, vi, 1, sd)).sum::<f64>() / 3.0;
                let b = seeds.iter().map(|&sd| stall_gap(n, vi, 3, sd)).sum::<f64>() / 3.0;
                format!("{a:>6.0}/{b:>6.0}")
            }).collect();
            println!("vi {vi:>3}: {}", row.join(" | "));
        }
    }
    if what == "rotation" || what.is_empty() {
        println!("E6 honest rotation: p99 wait / max wait (blocks) / never-created share, T=3 (ideal wait = N)");
        for &vi in &vis {
            let row: Vec<String> = ns.iter().map(|&n| {
                let (p, m, z) = rotation(n, vi, 3, 11);
                format!("{p:>5}/{m:>5}/{:>2.0}%", z * 100.0)
            }).collect();
            println!("vi {vi:>3}: {}", row.join(" | "));
        }
    }
}
