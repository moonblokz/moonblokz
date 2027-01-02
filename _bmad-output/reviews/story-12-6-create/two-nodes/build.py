"""Builds the firmware for the trial with two nodes (Story 12.6, AC9 points 2 and 3): python3 -I build.py <folder> [features]

In a copy of the repository it adds what the node does not have yet: the console command /T_<n>_,
which submits transaction <n> of a list built into the image and sends it, and a task on Core 1
that logs its longest pause. Transaction 0 registers node #1, the others pay and vote for it.
Gives <folder>/node.uf2. The keys are test keys: node #0 has 01 repeated, node #1 has 02.
"""
import os, subprocess, sys

here = os.path.dirname(os.path.abspath(__file__))
root = os.path.abspath(os.path.join(here, *[".."] * 4))
out = os.path.abspath(sys.argv[1])
features = sys.argv[2] if len(sys.argv) > 2 else "schnorr,logging,stack-report"
os.makedirs(out, exist_ok=True)
skip = [x for name in ("target", ".git", ".claude") for x in ("--exclude", name)]
subprocess.run(["rsync", "-a", "--delete", *skip, root + "/crates", root + "/firmware", out], check=True)


def edit(path, *pairs):
    with open(os.path.join(out, path)) as f:
        text = f.read()
    for old, new in pairs:
        assert text.count(old) == 1, (path, text.count(old), old)
        text = text.replace(old, new)
    with open(os.path.join(out, path), "w") as f:
        f.write(text)


RUNTIME = "crates/moonblokz-node-runtime/src/"
edit(RUNTIME + "lib.rs",
     ("pub enum LocalCommand {\n", "pub enum LocalCommand {\n    Transaction(&'static [u8]),\n"),
     ("            Either3::Second(LocalCommand::Genesis { currency }) => {",
      "            Either3::Second(LocalCommand::Transaction(bytes)) => next = node.submit(bytes),\n"
      "            Either3::Second(LocalCommand::Genesis { currency }) => {"))
edit(RUNTIME + "bridge.rs",
     ("    // --- From the radio --", """    #[inline(never)]
    pub(crate) fn submit(&mut self, bytes: &[u8]) -> NextCall {
        let view = TransactionView::from_bytes(bytes).expect("a transaction");
        let hash = view.hash();
        let (outcome, next) = self.bc.submit_local_transaction(view, now_ms());
        let taken = !matches!(outcome, moonblokz_blockchain::LocalTransactionOutcome::Rejected(_));
        log::info!("trial: transaction taken={taken}");
        if let Some(message) = self.mempool_message(Kind::Transaction, &hash) {
            self.send(Kind::Transaction, Ok(message));
        }
        next
    }

    // --- From the radio --"""))
edit(RUNTIME + "tests/radio.rs",
     ("#[test]\nfn the_radio_seed_is_pinned() {", """#[test]
fn trial_files() {
    let mut list = Vec::new();
    let mut add = |bytes: &[u8]| {
        list.extend((bytes.len() as u16).to_le_bytes());
        list.extend(bytes);
    };
    add(registration().as_bytes());
    for comment in 0..60 {
        add(transfer(1, comment).as_bytes());
    }
    let to = |name| std::format!("{}/{name}", std::env!("TRIAL"));
    std::fs::write(to("transactions.bin"), list).unwrap();
    // Every parameter at its default but the scheme, which has to be named.
    let scheme = [1, 0, parameter::SIGNATURE_SCHEME, 1, moonblokz_crypto::SIGNATURE_SCHEME];
    std::fs::write(to("config.bin"), scheme).unwrap();
    std::fs::write(to("key.bin"), anchor()).unwrap();
}

#[test]
fn the_radio_seed_is_pinned() {"""))
edit("firmware/moonblokz-node-rp2040/src/main.rs",
     ('        if !trimmed.starts_with("/G_") {', """        if trimmed.starts_with("/T_") {
            let mut rest: &'static [u8] = include_bytes!(env!("TRIAL_TRANSACTIONS"));
            let n = parse_command_parameter(trimmed, 0).and_then(|n| n.parse().ok());
            for _ in 0..n.unwrap_or(0usize) {
                rest = &rest[2 + usize::from(u16::from_le_bytes([rest[0], rest[1]]))..];
            }
            let length = usize::from(u16::from_le_bytes([rest[0], rest[1]]));
            LOCAL_COMMANDS.send(LocalCommand::Transaction(&rest[2..][..length])).await;
            continue;
        }
        if !trimmed.starts_with("/G_") {"""),
     ("/// The painted-stack helpers, shared", """/// The longest time Core 1 did not get to this task: a flash erase stops the core.
#[embassy_executor::task]
async fn pause_meter() {
    let (mut last, mut longest) = (Instant::now(), 0);
    let mut report = last + Duration::from_secs(60);
    loop {
        Timer::after_millis(1).await;
        let now = Instant::now();
        longest = longest.max((now - last).as_micros());
        last = now;
        if now > report {
            log::info!("trial: core1 longest pause {} us", longest);
            (longest, report) = (0, now + Duration::from_secs(60));
        }
    }
}

/// The painted-stack helpers, shared"""),
     ("                spawner.spawn(heartbeat(&CORE1_ALIVE)).unwrap();\n",
      "                spawner.spawn(heartbeat(&CORE1_ALIVE)).unwrap();\n                spawner.spawn(pause_meter()).unwrap();\n"))

env = dict(os.environ, TRIAL=out, RUST_MIN_STACK="4194304", TRIAL_TRANSACTIONS=out + "/transactions.bin",
           MOONBLOKZ_NODE_ZERO_PUBLIC_KEY=out + "/key.bin", MOONBLOKZ_GENESIS_CHAIN_CONFIG=out + "/config.bin")
scheme = features.split(",")[0]
subprocess.run(["cargo", "test", "-q", "--lib", "--no-default-features", "--features", scheme + ",block-size-2015",
                "trial_files"], cwd=out + "/crates/moonblokz-node-runtime", env=env, check=True)
node = out + "/firmware/moonblokz-node-rp2040"
subprocess.run(["cargo", "build", "-q", "--release", "--no-default-features", "--features", features],
               cwd=node, env=env, check=True)
subprocess.run(["elf2uf2-rs", node + "/target/thumbv6m-none-eabi/release/moonblokz-node-rp2040", out + "/node.uf2"],
               check=True)
print(out + "/node.uf2")
