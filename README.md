# MoonBlokz

**A blockchain that works without the internet.** The nodes are small, cheap radio devices. They talk to each other directly over LoRa, and together they keep one shared ledger of who owes what to whom. There is no central server and no operator: whoever runs the nodes owns the network.

![The radio simulator with a network of 100 nodes](tools/moonblokz-radio-simulator/docs/images/screenshot1.png)

> **MoonBlokz is under development and not ready for real value.** Do not use it for real money. There is no token sale, and there is no public network to join.

## What it is for

MoonBlokz is meant for places where people or machines have to settle things with each other, and where nobody can count on the internet or a central service.

- **Communities.** A village, a small town or a city district owns a payment network of its own. It is used every day, at the market, in the corner shop, between neighbours, so nothing has to be switched on when the central systems fail: it is already running. This local resilience is the first goal of my work.
- **Farms.** Neighbouring farms share machines, fuel, water and storage, on fields without coverage, and the accounts keep themselves.
- **Work sites, ports and warehouses.** Many companies work in one large area. Deliveries, equipment and services are recorded and settled on the spot.
- **Disaster response and relief camps.** Supplies and work are accounted for where the infrastructure is damaged or never existed.
- **Off-grid communities and research expeditions.** Shared resources are tracked for months without a connection to the outside.
- **Machines among themselves.** Devices pay each other for energy, transport or data. The furthest form of this idea is an economy of machines in space, mining an asteroid far from any network on Earth.

These are the uses it is designed for, not running installations. [moonblokz.com](https://www.moonblokz.com) describes ten of them in more detail.

## What works and what does not yet

| Works today | Planned |
|---|---|
| The radio mesh, on LoRa boards and in the simulator, from the same code | The simulator shows the radio network only, not yet the blockchain |
| The blockchain as a library: blocks, transactions, votes, competing branches, a bounded history, recovery after a restart | Nodes do not send blocks to each other over the radio yet |
| A node on a Raspberry Pi Pico that starts a chain, stores it and finds it again after a restart | A network of several nodes with one chain |
| Three signature schemes (Schnorr and two forms of BLS), chosen when the node is built | A ready-made version that you can install |

The [roadmap](ROADMAP.md) says what comes next.

## Try it without hardware

The simulator runs the radio code of the real nodes, up to hundreds of them, on your computer. You need Git and a recent stable [Rust](https://rustup.rs).

```sh
git clone https://github.com/moonblokz/moonblokz.git
cd moonblokz/tools/moonblokz-radio-simulator
cargo run --release
```

Choose the simulation mode and open `scenes/simulation/100_random_nodes.json`. Click a node and press *Start Measurement*: a message starts there, and you can watch it spread through the network. More in the [simulator's README](tools/moonblokz-radio-simulator/README.md).

*Tried on macOS. On Linux the simulator is built and its tests run with every change, but nobody has looked at its window there yet. Windows is not tried.*

## Use it in your own project

MoonBlokz is made of libraries, so a node can run beside your own code on the same microcontroller. In your `Cargo.toml`:

```toml
[dependencies]
moonblokz-node-runtime = { git = "https://github.com/moonblokz/moonblokz.git", default-features = false, features = ["schnorr", "block-size-2015"] }
moonblokz-radio-lib = { git = "https://github.com/moonblokz/moonblokz.git", default-features = false, features = ["radio-device-rp-lora-sx1262", "memory-config-medium"] }

# Cargo does not take these settings from a dependency.
[profile.release]
opt-level = "z"
lto = true
codegen-units = 1
panic = "abort"
```

This is for the RP2040: `rustup target add thumbv6m-none-eabi`, then `cargo build --release --target thumbv6m-none-eabi`. The interfaces still change without notice. A ready-made way to combine a node with your own code is planned; until then the [firmware](firmware/moonblokz-node-rp2040) is the example to follow.

## What is where

| Folder | Content |
|---|---|
| [`crates/`](crates) | The libraries: blockchain, votes, waiting transactions, storage, cryptography, configuration, radio, node runtime |
| [`firmware/`](firmware) | The node for the Raspberry Pi Pico with an SX1262 LoRa radio |
| [`tools/`](tools) | The radio simulator |
| [`moonblokz-info/`](moonblokz-info/moonblokz-index.md) | The knowledge base: how everything works, and why it was decided so |
| [`moonblokz-model/`](moonblokz-model) | Formal models of parts of the protocol |
| `_bmad-output/` | Plans, stories and reviews of the development |

## Learn more

- [How it works](docs/how-it-works.md), in two pages
- [How the code is checked](docs/verification.md), and what the checks do not cover
- The [article series](https://medium.com/moonblokz) and [moonblokz.com](https://www.moonblokz.com)
- [Ask a question](SUPPORT.md): everyone is welcome
- [Contribute](CONTRIBUTING.md) or [report a vulnerability](SECURITY.md)

I develop MoonBlokz with heavy use of AI; [here is how and why](AI.md).

## License

[MIT](LICENSE)
